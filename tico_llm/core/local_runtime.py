"""Native pre-compiled llama-server manager with auto-download and swap-safe execution."""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import socket
import stat
import subprocess
import tarfile
import time
import zipfile
from collections import deque
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any, Literal

import httpx
import psutil
from pydantic import BaseModel, Field

from tico_llm import USER_AGENT
from tico_llm.core.catalog import (
    CATALOG,
    ModelRuntimePlan,
    ModelSpec,
    get_model,
    plan_for_model,
    recommend_model,
)
from tico_llm.core.config import TicoSettings
from tico_llm.core.errors import (
    BinaryNotFoundError,
    ModelNotDownloadedError,
    ModelNotFoundError,
    RuntimeNotReadyError,
)
from tico_llm.core.hardware import HardwareProfile
from tico_llm.core.verify import (
    check_known_digest,
    digest_from_headers,
    sha256_of,
    verify_digest,
)
from tico_llm.core.winjob import assign as _assign_to_job

RuntimeState = Literal["stopped", "starting", "ready", "error"]
ProgressCallback = Callable[[int, int], None]

LLAMA_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"
FALLBACK_LLAMA_TAG = "b12966"


def _fallback_release_assets(tag: str = FALLBACK_LLAMA_TAG) -> list[dict[str, str]]:
    """Direct CDN URLs for a verified llama.cpp release (bypasses GitHub API 403 limits)."""
    base = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}"
    names = [
        f"llama-{tag}-bin-win-cuda-12.4-x64.zip",
        "cudart-llama-bin-win-cuda-12.4-x64.zip",
        f"llama-{tag}-bin-win-vulkan-x64.zip",
        f"llama-{tag}-bin-win-cpu-x64.zip",
        f"llama-{tag}-bin-win-cpu-arm64.zip",
        f"llama-{tag}-bin-ubuntu-vulkan-x64.tar.gz",
        f"llama-{tag}-bin-ubuntu-x64.tar.gz",
        f"llama-{tag}-bin-macos-arm64.tar.gz",
        f"llama-{tag}-bin-macos-x64.tar.gz",
    ]
    return [{"name": n, "browser_download_url": f"{base}/{n}"} for n in names]


class DownloadProgress(BaseModel):
    """How far along a model download started by the daemon is.

    Without this, a client that asks the daemon to switch to a model it does
    not have on disk gets a connection that simply hangs: the download runs
    inside the request, emits nothing, and the client times out long before a
    multi-gigabyte file arrives. The work survives the timeout, which makes the
    silence worse - the task outlives the only window that showed it.
    """

    model_id: str
    downloaded_bytes: int = 0
    total_bytes: int = 0

    @property
    def fraction(self) -> float | None:
        """0.0-1.0, or None when the server sent no content-length."""
        if self.total_bytes <= 0:
            return None
        return min(1.0, self.downloaded_bytes / self.total_bytes)


class RuntimeStatus(BaseModel):
    """Live telemetry for the managed local llama-server subprocess."""

    state: RuntimeState = "stopped"
    model_id: str | None = None
    model_name: str | None = None
    binary_path: str | None = None
    pid: int | None = None
    rss_mb: float = 0.0
    uptime_s: float = 0.0
    plan: ModelRuntimePlan | None = None
    error: str | None = None
    recent_logs: list[str] = Field(default_factory=list)
    #: Present only while the daemon is fetching weights for this runtime.
    download: DownloadProgress | None = None
    #: Whether the loaded model's chat template declares tools. A model without
    #: one (gemma3-4b, for instance) accepts a request carrying `tools`, ignores
    #: the field and answers from memory -- confidently, and wrongly. Silent
    #: invention is worse than a refusal, so clients are told up front.
    supports_tools: bool | None = None


def _exe_name(base: str) -> str:
    return f"{base}.exe" if os.name == "nt" else base


def find_llama_server_binary(settings: TicoSettings) -> Path | None:
    """Locate llama-server binary from config, ~/.tico/bin, or system PATH."""
    if settings.llama_bin:
        candidate = Path(settings.llama_bin).expanduser()
        if candidate.is_file():
            return candidate

    local_bin = settings.bin_dir / _exe_name("llama-server")
    if local_bin.is_file():
        return local_bin

    # Also inspect nested extracted directories under bin_dir
    if settings.bin_dir.exists():
        for match in settings.bin_dir.rglob(_exe_name("llama-server")):
            if match.is_file():
                return match

    found = shutil.which("llama-server")
    return Path(found) if found else None


def select_release_asset(
    assets: list[dict[str, Any]],
    hw: HardwareProfile,
) -> dict[str, Any] | None:
    """Pick the best pre-compiled llama.cpp release archive for the detected machine."""
    sys_name = hw.os_name.lower()
    arch = hw.arch.lower()
    is_arm = arch in {"arm64", "aarch64"}

    def _matches(name: str, *tokens: str) -> bool:
        low = name.lower()
        return all(t in low for t in tokens)

    # Filter to archives only (skip cudart-only archives and checksums)
    archives = [
        a
        for a in assets
        if isinstance(a.get("name"), str)
        and (a["name"].endswith(".zip") or a["name"].endswith(".tar.gz"))
        and "cudart" not in a["name"].lower()
    ]

    priorities: list[tuple[str, ...]] = []
    if sys_name == "windows":
        arch_tok = "arm64" if is_arm else "x64"
        if hw.best_backend == "cuda" and not is_arm:
            priorities.append(("win", "cuda", "12.", arch_tok))
            priorities.append(("win", "cuda", "cu12", arch_tok))
            priorities.append(("win", "cuda", arch_tok))
        if hw.best_backend in {"vulkan", "cuda"} and not is_arm:
            priorities.append(("win", "vulkan", arch_tok))
        if hw.has_avx2 and not is_arm:
            priorities.append(("win", "cpu", arch_tok))
            priorities.append(("win", "avx2", arch_tok))
        priorities.append(("win", "cpu", arch_tok))
        priorities.append(("win", "noavx", arch_tok))
    elif sys_name == "darwin":
        arch_tok = "arm64" if is_arm else "x64"
        priorities.append(("macos", arch_tok))
    else:
        arch_tok = "arm64" if is_arm else "x64"
        if hw.best_backend == "vulkan" and not is_arm:
            priorities.append(("ubuntu", "vulkan", arch_tok))
        priorities.append(("ubuntu", arch_tok))
        priorities.append(("linux", arch_tok))

    for tokens in priorities:
        for asset in archives:
            if _matches(asset["name"], *tokens):
                return asset
    return None


def _is_contained(dest: Path, root: Path) -> bool:
    """Path-component containment check (``startswith`` would accept ``bin-evil``)."""
    try:
        return dest == root or dest.is_relative_to(root)
    except (OSError, ValueError):
        return False


def _safe_extract_zip(archive_path: Path, target_dir: Path) -> None:
    """Extract a zip, rejecting absolute paths and traversal outside ``target_dir``."""
    target_resolved = target_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            name = member.filename
            if name.startswith(("/", "\\")) or Path(name).is_absolute():
                raise RuntimeError(f"Unsafe zip entry detected: {name}")
            dest = (target_resolved / name).resolve()
            if not _is_contained(dest, target_resolved):
                raise RuntimeError(f"Unsafe zip entry detected: {name}")
            zf.extract(member, target_dir)


def _safe_extract_tar(archive_path: Path, target_dir: Path) -> None:
    """Extract a tar with the ``data`` filter.

    The filter rejects what a name check cannot see: symlinks and hardlinks
    escaping the destination, device nodes, and setuid/setgid bits.
    """
    target_resolved = target_dir.resolve()
    with tarfile.open(archive_path, "r:*") as tf:
        for member in tf.getmembers():
            if member.name.startswith("/") or Path(member.name).is_absolute():
                raise RuntimeError(f"Unsafe tar entry detected: {member.name}")
            dest = (target_resolved / member.name).resolve()
            if not _is_contained(dest, target_resolved):
                raise RuntimeError(f"Unsafe tar entry detected: {member.name}")
        tf.extractall(target_dir, filter="data")



# ---------------------------------------------------------------------------
# Stale process recovery
# ---------------------------------------------------------------------------

#: Filenames under the data directory recording the PID of each spawned server.
PIDFILE_NAMES = {"chat": "llama-server.pid", "embed": "llama-embed.pid"}


def pidfile_path(settings: TicoSettings, kind: str = "chat") -> Path:
    """Where the PID of the ``kind`` llama-server is recorded."""
    return settings.data_dir / PIDFILE_NAMES[kind]


def _record_pid(settings: TicoSettings, kind: str, pid: int) -> None:
    with contextlib.suppress(OSError):
        pidfile_path(settings, kind).write_text(str(pid), encoding="utf-8")


def _clear_pid(settings: TicoSettings, kind: str) -> None:
    with contextlib.suppress(OSError):
        pidfile_path(settings, kind).unlink(missing_ok=True)


def _is_our_llama_server(proc: psutil.Process, settings: TicoSettings) -> bool:
    """Confirm a PID really is a llama-server we launched.

    PIDs are recycled by the OS, so a recorded number alone proves nothing: by
    the time we read it, it may belong to an unrelated program. Two independent
    checks must agree -- the executable is named ``llama-server`` *and* it lives
    under our data directory -- before we are willing to kill anything.
    """
    try:
        name = (proc.name() or "").lower()
        exe = proc.exe()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
    if not name.startswith("llama-server"):
        return False
    try:
        return Path(exe).resolve().is_relative_to(settings.data_dir.resolve())
    except (OSError, ValueError):
        return False


def reap_stale_servers(settings: TicoSettings) -> list[int]:
    """Kill llama-server processes left behind by an unclean shutdown.

    Needed because a daemon killed without a signal -- a closed terminal, or
    Windows Task Scheduler ending the task with ``TerminateProcess`` -- never
    runs its shutdown path, so the model server it spawned keeps running and
    holding both the port and several GB of RAM.

    Returns the PIDs actually terminated.
    """
    killed: list[int] = []
    for kind in PIDFILE_NAMES:
        path = pidfile_path(settings, kind)
        try:
            pid = int(path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            continue
        try:
            proc = psutil.Process(pid)
        except psutil.NoSuchProcess:
            _clear_pid(settings, kind)
            continue
        if not _is_our_llama_server(proc, settings):
            # The PID was recycled; the file is stale but the process is innocent.
            _clear_pid(settings, kind)
            continue
        with contextlib.suppress(psutil.Error):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except psutil.TimeoutExpired:
                proc.kill()
            killed.append(pid)
        _clear_pid(settings, kind)
    return killed


class DownloadResult(BaseModel):
    """Outcome of a streamed download, including digests for verification."""

    path: Path
    sha256: str
    upstream_sha256: str | None = None


async def _stream_download(
    url: str,
    dest_path: Path,
    on_progress: ProgressCallback | None = None,
    resume: bool = True,
) -> DownloadResult:
    """Download a file atomically via .part file with optional HTTP Range resume.

    Returns the SHA-256 of the bytes actually written plus any digest the
    upstream advertised, so the caller can verify before using the artifact.
    """
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_suffix(dest_path.suffix + ".part")

    headers: dict[str, str] = {"User-Agent": USER_AGENT}
    existing_bytes = 0
    if resume and part_path.exists():
        existing_bytes = part_path.stat().st_size
        if existing_bytes > 0:
            headers["Range"] = f"bytes={existing_bytes}-"

    timeout = httpx.Timeout(30.0, read=120.0)
    async with (
        httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client,
        client.stream("GET", url, headers=headers) as resp,
    ):
        if resp.status_code == 416 and part_path.exists():
            part_path.replace(dest_path)
            return DownloadResult(path=dest_path, sha256=sha256_of(dest_path))
        resp.raise_for_status()

        upstream_digest = digest_from_headers(resp.headers)
        is_partial = resp.status_code == 206
        mode = "ab" if is_partial else "wb"
        downloaded = existing_bytes if is_partial else 0
        content_len = int(resp.headers.get("content-length", "0") or 0)
        total = (existing_bytes + content_len) if (is_partial and content_len) else content_len

        with part_path.open(mode) as fh:
            async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                fh.write(chunk)
                downloaded += len(chunk)
                if on_progress:
                    on_progress(downloaded, total)

    part_path.replace(dest_path)
    return DownloadResult(
        path=dest_path,
        sha256=sha256_of(dest_path),
        upstream_sha256=upstream_digest,
    )


def select_cudart_asset(
    assets: list[dict[str, Any]],
    main_asset_name: str,
) -> dict[str, Any] | None:
    """Find matching cudart DLL bundle for a Windows CUDA llama.cpp archive."""
    low = main_asset_name.lower()
    if "win" not in low or "cuda" not in low:
        return None
    # e.g. llama-b12966-bin-win-cuda-12.4-x64.zip -> suffix after "-bin-" is "win-cuda-12.4-x64.zip"
    if "-bin-" in low:
        suffix = low.split("-bin-", 1)[1]
        for asset in assets:
            name = str(asset.get("name", "")).lower()
            if name.startswith("cudart-") and name.endswith(suffix):
                return asset
    return None


async def ensure_llama_server(
    settings: TicoSettings,
    hw: HardwareProfile,
    on_progress: ProgressCallback | None = None,
    allow_unverified: bool = False,
) -> Path:
    """Ensure a pre-compiled llama-server binary exists locally, downloading if needed.

    The archive is executed afterwards, so its digest is recorded on first
    download and compared on every later one (see :mod:`tico_llm.core.verify`).
    """
    existing = find_llama_server_binary(settings)
    if existing:
        return existing

    settings.ensure_dirs()
    api_headers = {"User-Agent": USER_AGENT}
    gh_token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if gh_token:
        api_headers["Authorization"] = f"Bearer {gh_token}"

    releases: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            headers=api_headers,
        ) as client:
            resp = await client.get(LLAMA_RELEASES_API)
            resp.raise_for_status()
            payload = resp.json()
            releases = payload if isinstance(payload, list) else [payload]
    except Exception:
        # Fallback to pinned release CDN URLs on GitHub API 403 rate limit / transient error
        releases = [{"tag_name": FALLBACK_LLAMA_TAG, "assets": _fallback_release_assets()}]

    asset: dict[str, Any] | None = None
    matched_assets: list[dict[str, Any]] = []
    for release in releases:
        rel_assets = release.get("assets", []) if isinstance(release, dict) else []
        candidate = select_release_asset(rel_assets, hw)
        if candidate is not None:
            asset = candidate
            matched_assets = rel_assets
            break

    if not asset:
        fallback_assets = _fallback_release_assets()
        asset = select_release_asset(fallback_assets, hw)
        matched_assets = fallback_assets

    if not asset:
        raise BinaryNotFoundError(
            f"No pre-built llama.cpp binary is published for "
            f"{hw.os_name}/{hw.arch} ({hw.best_backend}).",
            hint="Build or install llama-server yourself and point "
            "TICO_LLAMA_BIN at it.",
        )

    archive_path = settings.bin_dir / asset["name"]
    result = await _stream_download(
        asset["browser_download_url"],
        archive_path,
        on_progress=on_progress,
        resume=False,
    )
    verify_digest(
        archive_path, result.sha256, result.upstream_sha256, label=asset["name"]
    )
    check_known_digest(
        settings.bin_dir,
        asset["name"],
        result.sha256,
        label=f"llama.cpp archive {asset['name']}",
        allow_unverified=allow_unverified,
    )

    if archive_path.name.endswith(".zip"):
        _safe_extract_zip(archive_path, settings.bin_dir)
    else:
        _safe_extract_tar(archive_path, settings.bin_dir)

    archive_path.unlink(missing_ok=True)

    # On Windows CUDA builds, also bundle matching cudart DLLs so zero CUDA Toolkit is required
    cudart_asset = select_cudart_asset(matched_assets, asset["name"])
    if cudart_asset is not None:
        cudart_path = settings.bin_dir / cudart_asset["name"]
        cudart_result = await _stream_download(
            cudart_asset["browser_download_url"],
            cudart_path,
            on_progress=on_progress,
            resume=False,
        )
        verify_digest(
            cudart_path,
            cudart_result.sha256,
            cudart_result.upstream_sha256,
            label=cudart_asset["name"],
        )
        check_known_digest(
            settings.bin_dir,
            cudart_asset["name"],
            cudart_result.sha256,
            label=f"CUDA runtime bundle {cudart_asset['name']}",
            allow_unverified=allow_unverified,
        )
        if cudart_path.name.endswith(".zip"):
            _safe_extract_zip(cudart_path, settings.bin_dir)
        else:
            _safe_extract_tar(cudart_path, settings.bin_dir)
        cudart_path.unlink(missing_ok=True)

    binary = find_llama_server_binary(settings)
    if not binary:
        raise BinaryNotFoundError(
            "The archive downloaded successfully but contains no llama-server executable.",
            hint="The upstream release layout may have changed; please open an issue.",
        )

    if os.name != "nt":
        binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return binary


def get_local_model_path(settings: TicoSettings, model: ModelSpec) -> Path:
    return settings.models_dir / model.hf_filename


def is_model_downloaded(settings: TicoSettings, model: ModelSpec) -> bool:
    path = get_local_model_path(settings, model)
    return path.is_file() and path.stat().st_size > 1024 * 1024


def _partial_path(model_path: Path) -> Path:
    return model_path.with_suffix(model_path.suffix + ".part")


def model_disk_bytes(settings: TicoSettings, model: ModelSpec) -> int:
    """Bytes this model occupies on disk, counting an interrupted download.

    The ``.part`` of a download that was cancelled can be several gigabytes and
    appears nowhere else, so leaving it out would under-report exactly the
    space a person is trying to reclaim.
    """
    path = get_local_model_path(settings, model)
    total = 0
    for candidate in (path, _partial_path(path)):
        if candidate.is_file():
            total += candidate.stat().st_size
    return total


def delete_local_model(settings: TicoSettings, model: ModelSpec) -> int:
    """Remove the weights and any partial download; return the bytes freed."""
    path = get_local_model_path(settings, model)
    freed = 0
    for candidate in (path, _partial_path(path)):
        if candidate.is_file():
            size = candidate.stat().st_size
            candidate.unlink()
            freed += size
    return freed


async def ensure_model_downloaded(
    settings: TicoSettings,
    model: ModelSpec,
    on_progress: ProgressCallback | None = None,
    allow_unverified: bool = False,
) -> Path:
    """Download a GGUF model from HuggingFace if not already cached locally.

    Verifies the written bytes against the catalog's pinned ``sha256`` when
    present, otherwise against the SHA-256 HuggingFace advertises for the LFS
    object. A mismatch discards the file rather than loading it.
    """
    settings.ensure_dirs()
    dest = get_local_model_path(settings, model)
    if is_model_downloaded(settings, model):
        return dest
    result = await _stream_download(
        model.download_url, dest, on_progress=on_progress, resume=True
    )
    expected = model.sha256 or (None if allow_unverified else result.upstream_sha256)
    verify_digest(dest, result.sha256, expected, label=f"model {model.id}")
    return result.path


def _supports_flash_attn_value(binary_path: Path) -> bool:
    """Detect whether llama-server expects `-fa on` (newer) vs boolean `-fa` (older)."""
    try:
        out = subprocess.check_output(
            [str(binary_path), "--help"],
            text=True,
            timeout=5,
            stderr=subprocess.STDOUT,
        )
        return "--flash-attn [on|off|auto]" in out or "-fa, --flash-attn [" in out
    except Exception:
        return True


def _refuse_if_port_taken(host: str, port: int) -> None:
    """Fail loudly when something else already holds the chat port.

    Binding is the only honest test: a free port accepts the bind and is
    released immediately, while a taken one raises before any process is
    spawned, so no half-started server is left behind.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((host, port))
    except OSError as exc:
        raise RuntimeNotReadyError(
            f"Port {port} is already in use, so the model cannot start.",
            hint=(
                "Another llama-server (or another Tico daemon) is holding it. "
                "Stop it and try again."
            ),
        ) from exc
    finally:
        probe.close()


def _supports_jinja(binary_path: Path) -> bool:
    """Detect whether llama-server can apply the model's own chat template.

    Without ``--jinja`` the server ignores the request's ``tools`` field
    entirely: the model is never shown a tool, improvises a format of its own
    and no ``tool_calls`` ever come back. Older builds lack the flag, and
    passing it there is fatal at startup, so it is probed rather than assumed.
    """
    try:
        out = subprocess.check_output(
            [str(binary_path), "--help"],
            text=True,
            timeout=5,
            stderr=subprocess.STDOUT,
        )
        return "--jinja" in out
    except Exception:
        return False


def build_llama_server_cmd(
    binary_path: Path,
    model_path: Path,
    plan: ModelRuntimePlan,
    host: str,
    port: int,
    embedding_mode: bool = False,
    flash_attn_takes_value: bool | None = None,
    jinja_supported: bool | None = None,
) -> list[str]:
    """Construct swap-safe llama-server CLI arguments from a ModelRuntimePlan."""
    cmd = [
        str(binary_path),
        "--model",
        str(model_path),
        "--host",
        host,
        "--port",
        str(port),
        "--ctx-size",
        str(plan.ctx_size),
        "--threads",
        str(plan.threads),
        "--batch-size",
        str(plan.batch_size),
        "--n-gpu-layers",
        str(plan.n_gpu_layers),
        "--alias",
        plan.model.id,
        "--no-webui",
    ]

    if embedding_mode:
        cmd.extend(["--embedding", "--pooling", "mean"])
    else:
        # Native tool calling lives or dies here: the model's own template is
        # what defines the call syntax and lets the server parse it back into
        # `tool_calls`. An embedding server never chats, so it is skipped.
        supports_jinja = (
            _supports_jinja(binary_path) if jinja_supported is None else jinja_supported
        )
        if supports_jinja:
            cmd.append("--jinja")
        cmd.extend(
            [
                "--cache-type-k",
                plan.cache_type_k,
                "--cache-type-v",
                plan.cache_type_v,
            ]
        )
        if plan.flash_attn:
            takes_val = (
                _supports_flash_attn_value(binary_path)
                if flash_attn_takes_value is None
                else flash_attn_takes_value
            )
            if takes_val:
                cmd.extend(["--flash-attn", "on"])
            else:
                cmd.append("--flash-attn")

    return cmd


class LocalLlamaRuntime:
    """Manages the lifecycle and OpenAI-compatible HTTP calls of local llama-server."""

    def __init__(self, settings: TicoSettings, hw: HardwareProfile) -> None:
        self.settings = settings
        self.hw = hw
        self._proc: asyncio.subprocess.Process | None = None
        self._log_task: asyncio.Task[None] | None = None
        self._logs: deque[str] = deque(maxlen=100)
        self._state: RuntimeState = "stopped"
        self._plan: ModelRuntimePlan | None = None
        self._binary_path: Path | None = None
        self._started_at: float | None = None
        self._error: str | None = None
        self._supports_tools: bool | None = None
        #: Set only while this runtime is fetching weights; see DownloadProgress.
        self._download: DownloadProgress | None = None
        self._lock = asyncio.Lock()

        # Optional lightweight embedding server (started only if enabled & downloaded)
        self._embed_proc: asyncio.subprocess.Process | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.settings.llama_host}:{self.settings.llama_port}"

    @property
    def embed_base_url(self) -> str:
        return f"http://{self.settings.llama_host}:{self.settings.embed_port}"

    @property
    def is_ready(self) -> bool:
        return self._state == "ready" and self._proc is not None and self._proc.returncode is None

    @property
    def active_model_id(self) -> str | None:
        return self._plan.model.id if self._plan else None

    @property
    def active_ctx_size(self) -> int | None:
        """Context window (tokens) of the currently loaded local model, if ready."""
        return self._plan.ctx_size if self._plan else None

    @property
    def embed_running(self) -> bool:
        """True while the embedding server holds its weights open."""
        return self._embed_proc is not None and self._embed_proc.returncode is None

    @property
    def download_progress(self) -> DownloadProgress | None:
        """The download in flight, if any.

        Readable without the lock on purpose: ``start()`` holds the lock for
        the whole download, so anything that waited for the lock to find out
        would wait out the download itself.
        """
        return self._download

    def status(self) -> RuntimeStatus:
        pid = self._proc.pid if (self._proc and self._proc.returncode is None) else None
        rss_mb = 0.0
        if pid is not None:
            try:
                rss_mb = round(psutil.Process(pid).memory_info().rss / (1024**2), 1)
            except Exception:
                rss_mb = 0.0
        elif self._state == "ready":
            self._state = "error"
            self._error = "The llama-server process exited unexpectedly."

        uptime_s = (
            round(time.monotonic() - self._started_at, 1) if (self._started_at and pid) else 0.0
        )
        return RuntimeStatus(
            download=self._download,
            state=self._state,
            model_id=self._plan.model.id if self._plan else None,
            model_name=self._plan.model.display_name if self._plan else None,
            binary_path=str(self._binary_path) if self._binary_path else None,
            pid=pid,
            rss_mb=rss_mb,
            uptime_s=uptime_s,
            plan=self._plan,
            error=self._error,
            recent_logs=list(self._logs),
            supports_tools=self._supports_tools,
        )

    async def _drain_logs(self, stream: asyncio.StreamReader | None) -> None:
        if stream is None:
            return
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    self._logs.append(text)
        except asyncio.CancelledError:
            return
        except Exception:
            return

    async def _probe_tool_support(self) -> bool | None:
        """Ask llama-server whether this model's chat template declares tools.

        ``/props`` carries the template the server will apply. A template with
        no ``tools`` section means the request's tool list is dropped before the
        model ever sees it. ``None`` means the question could not be answered,
        which must not be shown as a warning.
        """
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
                resp = await client.get(f"{self.base_url}/props")
                resp.raise_for_status()
                template = resp.json().get("chat_template") or ""
        except Exception:
            return None
        return "tools" in template and "tool_call" in template

    async def _wait_healthy(self, url: str, timeout_s: float = 90.0) -> None:
        deadline = time.monotonic() + timeout_s
        async with httpx.AsyncClient(timeout=2.0) as client:
            while time.monotonic() < deadline:
                if self._proc and self._proc.returncode is not None:
                    tail = "\n".join(list(self._logs)[-8:])
                    raise RuntimeError(
                        f"llama-server saiu com codigo {self._proc.returncode}.\n{tail}"
                    )
                try:
                    resp = await client.get(f"{url}/health")
                    if resp.status_code == 200:
                        return
                except Exception:
                    pass
                await asyncio.sleep(0.5)
        raise TimeoutError(f"llama-server did not become ready within {timeout_s:.0f}s.")

    async def start(
        self,
        model_id: str | None = None,
        auto_download: bool = True,
        on_progress: ProgressCallback | None = None,
    ) -> RuntimeStatus:
        """Start (or switch) llama-server with the requested or hardware-recommended model."""
        async with self._lock:
            target_id = model_id or self.settings.default_local_model
            if target_id:
                spec = get_model(target_id)
                if spec is None:
                    raise ModelNotFoundError(f"Unknown model id in catalog: {target_id}")
                plan = plan_for_model(spec, self.hw)
            else:
                plan = recommend_model(self.hw, prefer_coding=self.settings.prefer_coding)
                if not auto_download and not is_model_downloaded(self.settings, plan.model):
                    downloaded_safe = [
                        plan_for_model(m, self.hw)
                        for m in CATALOG
                        if m.role in {"chat", "code"} and is_model_downloaded(self.settings, m)
                    ]
                    safe_first = [p for p in downloaded_safe if p.fits_safely] or downloaded_safe
                    if safe_first:
                        plan = max(safe_first, key=lambda p: p.model.quality_score)

            if self.is_ready and self._plan and self._plan.model.id == plan.model.id:
                return self.status()

            await self._stop_unlocked()
            # A previous daemon may have been killed without running its
            # shutdown path, leaving a server holding the port and the RAM.
            reap_stale_servers(self.settings)
            self._state = "starting"
            self._error = None
            self._plan = plan
            self._logs.clear()

            try:
                if auto_download:
                    binary = await ensure_llama_server(self.settings, self.hw)

                    # Record progress on the runtime as well as forwarding it,
                    # so a client that is not holding this request - or whose
                    # request already timed out - can still see the download.
                    def _track(done: int, total: int, _mid: str = plan.model.id) -> None:
                        self._download = DownloadProgress(
                            model_id=_mid, downloaded_bytes=done, total_bytes=total
                        )
                        if on_progress:
                            on_progress(done, total)

                    self._download = DownloadProgress(model_id=plan.model.id)
                    try:
                        model_path = await ensure_model_downloaded(
                            self.settings, plan.model, on_progress=_track
                        )
                    finally:
                        self._download = None
                else:
                    binary = find_llama_server_binary(self.settings)
                    if not binary:
                        raise BinaryNotFoundError(
                            "llama-server is not installed.",
                            hint="Run `tico setup` first.",
                        )
                    model_path = get_local_model_path(self.settings, plan.model)
                    if not is_model_downloaded(self.settings, plan.model):
                        raise ModelNotDownloadedError(
                            f"Model {plan.model.id} has not been downloaded.",
                            hint=f"Run `tico pull {plan.model.id}`.",
                        )

                self._binary_path = binary
                # A foreign listener on the chat port is the worst failure this
                # class has: the new server cannot bind, dies quietly, and every
                # request is answered by whatever was already there -- under the
                # name of the model the user just picked.
                _refuse_if_port_taken(self.settings.llama_host, self.settings.llama_port)
                cmd = build_llama_server_cmd(
                    binary_path=binary,
                    model_path=model_path,
                    plan=plan,
                    host=self.settings.llama_host,
                    port=self.settings.llama_port,
                )

                creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                self._proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    creationflags=creationflags,
                )
                _assign_to_job(self._proc.pid)
                _record_pid(self.settings, "chat", self._proc.pid)
                self._log_task = asyncio.create_task(self._drain_logs(self._proc.stdout))
                await self._wait_healthy(self.base_url, timeout_s=120.0)
                self._started_at = time.monotonic()
                self._supports_tools = await self._probe_tool_support()
                self._state = "ready"
                return self.status()
            except Exception as exc:
                self._state = "error"
                self._error = str(exc)
                await self._stop_unlocked(keep_error=True)
                raise

    async def _stop_unlocked(self, keep_error: bool = False) -> None:
        if self._proc is not None:
            if self._proc.returncode is None:
                self._proc.terminate()
                try:
                    await asyncio.wait_for(self._proc.wait(), timeout=5.0)
                except TimeoutError:
                    self._proc.kill()
                    await self._proc.wait()
            self._proc = None
        self._supports_tools = None
        _clear_pid(self.settings, "chat")

        if self._log_task is not None:
            self._log_task.cancel()
            self._log_task = None

        self._started_at = None
        if not keep_error:
            self._state = "stopped"
            self._error = None

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_unlocked()
            await self.stop_embedding_server()

    async def ensure_embedding_server(self) -> bool:
        """Start optional tiny llama-server --embedding if enabled and downloaded."""
        if not self.settings.enable_embeddings:
            return False
        if self._embed_proc and self._embed_proc.returncode is None:
            return True

        embed_spec = get_model("nomic-embed-text-v1.5-q8")
        binary = find_llama_server_binary(self.settings)
        if not embed_spec or not binary or not is_model_downloaded(self.settings, embed_spec):
            return False

        plan = plan_for_model(embed_spec, self.hw)
        cmd = build_llama_server_cmd(
            binary_path=binary,
            model_path=get_local_model_path(self.settings, embed_spec),
            plan=plan,
            host=self.settings.llama_host,
            port=self.settings.embed_port,
            embedding_mode=True,
        )
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._embed_proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=creationflags,
        )
        _assign_to_job(self._embed_proc.pid)
        _record_pid(self.settings, "embed", self._embed_proc.pid)
        deadline = time.monotonic() + 25.0
        async with httpx.AsyncClient(timeout=1.5) as client:
            while time.monotonic() < deadline:
                if self._embed_proc.returncode is not None:
                    self._embed_proc = None
                    _clear_pid(self.settings, "embed")
                    return False
                try:
                    resp = await client.get(f"{self.embed_base_url}/health")
                    if resp.status_code == 200:
                        return True
                except Exception:
                    pass
                await asyncio.sleep(0.3)
        await self.stop_embedding_server()
        return False

    async def stop_embedding_server(self) -> None:
        if self._embed_proc is not None:
            if self._embed_proc.returncode is None:
                self._embed_proc.terminate()
                try:
                    await asyncio.wait_for(self._embed_proc.wait(), timeout=3.0)
                except TimeoutError:
                    self._embed_proc.kill()
                    await self._embed_proc.wait()
            self._embed_proc = None
        _clear_pid(self.settings, "embed")

    async def embed(self, texts: list[str]) -> list[list[float]] | None:
        """Generate lightweight local embeddings via llama-server, or None if unavailable."""
        if not texts or not await self.ensure_embedding_server():
            return None
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self.embed_base_url}/v1/embeddings",
                    json={"input": texts, "model": "nomic-embed-text-v1.5-q8"},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                data.sort(key=lambda item: item.get("index", 0))
                return [item["embedding"] for item in data]
        except Exception:
            return None

    async def tokenize(self, text: str) -> int | None:
        """Count exact tokens via llama-server ``/tokenize``, or None if unavailable."""
        if not text:
            return 0
        if not self.is_ready:
            return None
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{self.base_url}/tokenize",
                    json={"content": text},
                )
                resp.raise_for_status()
                tokens = resp.json().get("tokens")
                return len(tokens) if isinstance(tokens, list) else None
        except Exception:
            return None

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Forward a non-streaming OpenAI chat completion request to local llama-server."""
        if not self.is_ready:
            raise RuntimeNotReadyError(
                "The local runtime is not running.",
                hint="Start a model first.",
            )
        req_payload = {**payload, "stream": False}
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=300.0)) as client:
            resp = await client.post(f"{self.base_url}/v1/chat/completions", json=req_payload)
            resp.raise_for_status()
            return resp.json()

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        """Stream SSE chunks from local llama-server /v1/chat/completions."""
        if not self.is_ready:
            raise RuntimeNotReadyError(
                "The local runtime is not running.",
                hint="Start a model first.",
            )
        req_payload = {**payload, "stream": True}
        timeout = httpx.Timeout(10.0, read=300.0)
        async with (
            httpx.AsyncClient(timeout=timeout) as client,
            client.stream(
                "POST",
                f"{self.base_url}/v1/chat/completions",
                json=req_payload,
            ) as resp,
        ):
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line:
                    yield line + "\n\n"
