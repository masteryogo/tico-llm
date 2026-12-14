"""Tests for native llama-server asset selection and CLI flag generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tico_llm.core.catalog import get_model, plan_for_model
from tico_llm.core.hardware import GPUInfo, HardwareProfile
from tico_llm.core.local_runtime import (
    build_llama_server_cmd,
    select_cudart_asset,
    select_release_asset,
)


def _sample_hw(os_name: str, arch: str, backend: str, has_avx2: bool = True) -> HardwareProfile:
    gpus = []
    vram = 0.0
    if backend in {"cuda", "vulkan", "metal"}:
        vram = 8.0
        gpus.append(
            GPUInfo(
                name="Test GPU",
                vendor="nvidia" if backend == "cuda" else "amd",
                vram_total_gb=vram,
                vram_free_gb=7.0,
                backend=backend,  # type: ignore[arg-type]
                is_integrated=backend == "metal",
            )
        )
    return HardwareProfile(
        os_name=os_name,
        arch=arch,
        cpu_brand="Test CPU",
        cpu_cores_physical=4,
        cpu_cores_logical=8,
        has_avx2=has_avx2,
        has_avx512=False,
        ram_total_gb=8.0,
        ram_available_gb=6.0,
        swap_total_gb=2.0,
        gpus=gpus,
        best_backend=backend,  # type: ignore[arg-type]
        dedicated_vram_gb=vram,
        safe_ram_budget_gb=5.1,
        tier="low",
        recommended_threads=3,
    )


def test_select_release_asset_matches_platform_and_backend() -> None:
    assets = [
        {"name": "llama-b12966-bin-win-cpu-x64.zip", "browser_download_url": "https://x/cpu.zip"},
        {
            "name": "llama-b12966-bin-win-cuda-12.4-x64.zip",
            "browser_download_url": "https://x/cuda12.zip",
        },
        {
            "name": "llama-b12966-bin-win-cuda-13.5-x64.zip",
            "browser_download_url": "https://x/cuda13.zip",
        },
        {
            "name": "llama-b12966-bin-win-vulkan-x64.zip",
            "browser_download_url": "https://x/vulkan.zip",
        },
        {
            "name": "cudart-llama-bin-win-cuda-12.4-x64.zip",
            "browser_download_url": "https://x/rt12.zip",
        },
        {
            "name": "llama-b12966-bin-ubuntu-x64.zip",
            "browser_download_url": "https://x/ubuntu.zip",
        },
        {
            "name": "llama-b12966-bin-macos-arm64.zip",
            "browser_download_url": "https://x/mac.zip",
        },
    ]

    cuda_asset = select_release_asset(assets, _sample_hw("Windows", "AMD64", "cuda"))
    assert cuda_asset is not None
    assert cuda_asset["name"] == "llama-b12966-bin-win-cuda-12.4-x64.zip"
    cudart = select_cudart_asset(assets, cuda_asset["name"])
    assert cudart is not None
    assert cudart["name"] == "cudart-llama-bin-win-cuda-12.4-x64.zip"

    assert (
        select_release_asset(assets, _sample_hw("Windows", "AMD64", "vulkan"))["name"]  # type: ignore[index]
        == "llama-b12966-bin-win-vulkan-x64.zip"
    )
    assert (
        select_release_asset(assets, _sample_hw("Windows", "AMD64", "cpu"))["name"]  # type: ignore[index]
        == "llama-b12966-bin-win-cpu-x64.zip"
    )
    assert (
        select_release_asset(assets, _sample_hw("Linux", "x86_64", "cpu"))["name"]  # type: ignore[index]
        == "llama-b12966-bin-ubuntu-x64.zip"
    )
    assert (
        select_release_asset(assets, _sample_hw("Darwin", "arm64", "metal"))["name"]  # type: ignore[index]
        == "llama-b12966-bin-macos-arm64.zip"
    )


def test_build_llama_server_cmd_enforces_kv_quantization_and_flash_attn() -> None:
    hw = _sample_hw("Windows", "AMD64", "cpu")
    spec = get_model("qwen2.5-3b-q4")
    assert spec is not None
    plan = plan_for_model(spec, hw)

    cmd = build_llama_server_cmd(
        binary_path=Path("C:/bin/llama-server.exe"),
        model_path=Path("C:/models/qwen2.5-3b.gguf"),
        plan=plan,
        host="127.0.0.1",
        port=8081,
        flash_attn_takes_value=True,
    )
    assert "--ctx-size" in cmd
    assert "--cache-type-k" in cmd
    assert "--cache-type-v" in cmd
    assert "--flash-attn" in cmd
    assert "on" in cmd
    assert "--no-webui" in cmd

    embed_cmd = build_llama_server_cmd(
        binary_path=Path("C:/bin/llama-server.exe"),
        model_path=Path("C:/models/nomic.gguf"),
        plan=plan,
        host="127.0.0.1",
        port=8082,
        embedding_mode=True,
    )
    assert "--embedding" in embed_cmd
    assert "--cache-type-k" not in embed_cmd



def _jinja_plan():
    hw = _sample_hw("Windows", "AMD64", "cpu")
    spec = get_model("qwen2.5-3b-q4")
    assert spec is not None
    return plan_for_model(spec, hw)


def test_chat_server_applies_the_models_own_template() -> None:
    """Without --jinja llama-server drops `tools`, so no tool is ever callable."""
    cmd = build_llama_server_cmd(
        binary_path=Path("C:/bin/llama-server.exe"),
        model_path=Path("C:/models/m.gguf"),
        plan=_jinja_plan(),
        host="127.0.0.1",
        port=8081,
        flash_attn_takes_value=True,
        jinja_supported=True,
    )
    assert "--jinja" in cmd


def test_old_binaries_without_jinja_still_start() -> None:
    """Passing an unknown flag is fatal at startup, so it is probed, not assumed."""
    cmd = build_llama_server_cmd(
        binary_path=Path("C:/bin/llama-server.exe"),
        model_path=Path("C:/models/m.gguf"),
        plan=_jinja_plan(),
        host="127.0.0.1",
        port=8081,
        flash_attn_takes_value=True,
        jinja_supported=False,
    )
    assert "--jinja" not in cmd


def test_embedding_server_does_not_need_a_chat_template() -> None:
    """An embedding server never chats, so the template buys nothing there."""
    cmd = build_llama_server_cmd(
        binary_path=Path("C:/bin/llama-server.exe"),
        model_path=Path("C:/models/nomic.gguf"),
        plan=_jinja_plan(),
        host="127.0.0.1",
        port=8081,
        embedding_mode=True,
        jinja_supported=True,
    )
    assert "--jinja" not in cmd


def test_port_already_taken_is_refused_before_spawning() -> None:
    """A foreign listener means every answer comes from the wrong model."""
    import socket as _socket

    from tico_llm.core.local_runtime import RuntimeNotReadyError, _refuse_if_port_taken

    holder = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    holder.bind(("127.0.0.1", 0))
    holder.listen(1)
    port = holder.getsockname()[1]
    try:
        with pytest.raises(RuntimeNotReadyError):
            _refuse_if_port_taken("127.0.0.1", port)
    finally:
        holder.close()


def test_free_port_passes_and_is_released() -> None:
    """The probe must not keep the port it just tested."""
    import socket as _socket

    from tico_llm.core.local_runtime import _refuse_if_port_taken

    scout = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    scout.bind(("127.0.0.1", 0))
    port = scout.getsockname()[1]
    scout.close()

    _refuse_if_port_taken("127.0.0.1", port)
    _refuse_if_port_taken("127.0.0.1", port)
