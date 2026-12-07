"""Cross-platform hardware detection (RAM, CPU, GPU/iGPU) for safe local LLM sizing."""

from __future__ import annotations

import contextlib
import ctypes
import os
import platform
import subprocess
from pathlib import Path
from typing import Literal

import psutil
from pydantic import BaseModel, Field

VendorType = Literal["nvidia", "amd", "intel", "apple", "unknown"]
BackendType = Literal["cuda", "vulkan", "metal", "cpu"]
HardwareTier = Literal["ultra_low", "low", "mid", "high", "enthusiast"]


class GPUInfo(BaseModel):
    """Detected discrete or integrated GPU."""

    name: str
    vendor: VendorType = "unknown"
    vram_total_gb: float = Field(ge=0.0)
    vram_free_gb: float = Field(ge=0.0)
    backend: BackendType = "cpu"
    is_integrated: bool = False


class HardwareProfile(BaseModel):
    """Complete host hardware profile used to pick safe LLM settings without swap."""

    os_name: str
    arch: str
    cpu_brand: str
    cpu_cores_physical: int = Field(ge=1)
    cpu_cores_logical: int = Field(ge=1)
    has_avx2: bool = False
    has_avx512: bool = False
    ram_total_gb: float = Field(gt=0.0)
    ram_available_gb: float = Field(ge=0.0)
    swap_total_gb: float = Field(ge=0.0)
    gpus: list[GPUInfo] = Field(default_factory=list)
    best_backend: BackendType = "cpu"
    dedicated_vram_gb: float = Field(ge=0.0)
    safe_ram_budget_gb: float = Field(ge=0.5)
    tier: HardwareTier = "low"
    recommended_threads: int = Field(ge=1)

    @property
    def has_gpu_acceleration(self) -> bool:
        return self.best_backend in {"cuda", "metal", "vulkan"} and self.dedicated_vram_gb >= 2.0

    @property
    def primary_gpu(self) -> GPUInfo | None:
        if not self.gpus:
            return None
        return max(self.gpus, key=lambda g: (not g.is_integrated, g.vram_total_gb))


def _infer_vendor(name: str) -> VendorType:
    low = name.lower()
    if "nvidia" in low or "geforce" in low or "rtx" in low or "gtx" in low or "quadro" in low:
        return "nvidia"
    if "amd" in low or "radeon" in low or "rx " in low:
        return "amd"
    if "intel" in low or "uhd" in low or "iris" in low or "arc" in low:
        return "intel"
    if "apple" in low:
        return "apple"
    return "unknown"


def _is_likely_integrated(name: str, vendor: VendorType) -> bool:
    low = name.lower()
    if vendor == "apple":
        return True
    if vendor == "intel":
        return "arc" not in low
    if vendor == "amd":
        return any(
            token in low
            for token in ("vega", "780m", "680m", "890m", "radeon(tm) graphics", "integrated")
        )
    return False


def _detect_cpu_brand() -> str:
    sys_name = platform.system()
    if sys_name == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(val, str) and val.strip():
                    return val.strip()
        except Exception:
            pass
    elif sys_name == "Linux":
        try:
            for line in Path("/proc/cpuinfo").read_text(errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except Exception:
            pass
    elif sys_name == "Darwin":
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                timeout=2,
                stderr=subprocess.DEVNULL,
            ).strip()
            if out:
                return out
        except Exception:
            pass
    return platform.processor() or platform.machine() or "Unknown CPU"


def _detect_cpu_simd() -> tuple[bool, bool]:
    """Return (has_avx2, has_avx512) without external dependencies."""
    sys_name = platform.system()
    if sys_name == "Windows":
        try:
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            # PF_AVX2_INSTRUCTIONS_AVAILABLE = 40, PF_AVX512F_INSTRUCTIONS_AVAILABLE = 41
            has_avx2 = bool(kernel32.IsProcessorFeaturePresent(40))
            has_avx512 = bool(kernel32.IsProcessorFeaturePresent(41))
            return has_avx2, has_avx512
        except Exception:
            return False, False
    if sys_name == "Linux":
        try:
            text = Path("/proc/cpuinfo").read_text(errors="ignore").lower()
            return (" avx2" in text or "\tavx2" in text), (" avx512f" in text)
        except Exception:
            return False, False
    if sys_name == "Darwin":
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.leaf7_features"],
                text=True,
                timeout=2,
                stderr=subprocess.DEVNULL,
            ).lower()
            return ("avx2" in out), ("avx512f" in out)
        except Exception:
            return False, False
    return False, False


def _detect_nvidia_gpus() -> list[GPUInfo]:
    """Query NVIDIA GPUs via nvidia-smi if available."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []

    gpus: list[GPUInfo] = []
    for raw_line in out.strip().splitlines():
        parts = [p.strip() for p in raw_line.split(",")]
        if len(parts) < 3:
            continue
        name = parts[0]
        try:
            total_gb = round(float(parts[1]) / 1024.0, 2)
            free_gb = round(float(parts[2]) / 1024.0, 2)
        except ValueError:
            continue
        gpus.append(
            GPUInfo(
                name=name,
                vendor="nvidia",
                vram_total_gb=max(0.0, total_gb),
                vram_free_gb=max(0.0, free_gb),
                backend="cuda",
                is_integrated=False,
            )
        )
    return gpus


def _detect_windows_registry_gpus() -> list[GPUInfo]:
    """Read display adapters and accurate 64-bit VRAM from Windows registry."""
    if platform.system() != "Windows":
        return []
    gpus: list[GPUInfo] = []
    try:
        import winreg

        base_path = r"SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as root:
            idx = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not subkey_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, subkey_name) as sub:
                        desc, _ = winreg.QueryValueEx(sub, "DriverDesc")
                        if not isinstance(desc, str) or not desc.strip():
                            continue
                        if "microsoft basic" in desc.lower() or "virtual" in desc.lower():
                            continue

                        vram_bytes = 0
                        for reg_val in (
                            "HardwareInformation.qwMemorySize",
                            "HardwareInformation.MemorySize",
                        ):
                            try:
                                raw, _ = winreg.QueryValueEx(sub, reg_val)
                                if isinstance(raw, int) and raw > 0:
                                    vram_bytes = raw
                                    break
                                if isinstance(raw, bytes) and len(raw) >= 4:
                                    vram_bytes = int.from_bytes(raw[:8], "little")
                                    break
                            except OSError:
                                continue

                        vendor = _infer_vendor(desc)
                        integrated = _is_likely_integrated(desc, vendor)
                        vram_gb = round(vram_bytes / (1024**3), 2) if vram_bytes > 0 else 0.0
                        backend: BackendType = (
                            "cuda"
                            if vendor == "nvidia"
                            else ("vulkan" if vendor in {"amd", "intel"} else "cpu")
                        )
                        gpus.append(
                            GPUInfo(
                                name=desc.strip(),
                                vendor=vendor,
                                vram_total_gb=vram_gb,
                                vram_free_gb=round(vram_gb * 0.85, 2),
                                backend=backend,
                                is_integrated=integrated,
                            )
                        )
                except OSError:
                    continue
    except Exception:
        return []
    return gpus


def _detect_linux_drm_gpus() -> list[GPUInfo]:
    """Inspect /sys/class/drm for AMD/Intel GPUs on Linux."""
    if platform.system() != "Linux":
        return []
    gpus: list[GPUInfo] = []
    drm = Path("/sys/class/drm")
    if not drm.exists():
        return []
    vendor_map: dict[str, VendorType] = {
        "0x1002": "amd",
        "0x8086": "intel",
        "0x10de": "nvidia",
    }
    for card in sorted(drm.glob("card[0-9]*")):
        dev = card / "device"
        vendor_file = dev / "vendor"
        if not vendor_file.exists():
            continue
        vendor_hex = vendor_file.read_text(errors="ignore").strip().lower()
        vendor = vendor_map.get(vendor_hex, "unknown")
        if vendor == "nvidia":
            continue  # handled more accurately by nvidia-smi
        vram_file = dev / "mem_info_vram_total"
        vram_gb = 0.0
        if vram_file.exists():
            with contextlib.suppress(ValueError):
                vram_gb = round(int(vram_file.read_text().strip()) / (1024**3), 2)
        name = f"{vendor.upper()} GPU ({card.name})"
        gpus.append(
            GPUInfo(
                name=name,
                vendor=vendor,
                vram_total_gb=vram_gb,
                vram_free_gb=round(vram_gb * 0.85, 2),
                backend="vulkan" if vendor in {"amd", "intel"} else "cpu",
                is_integrated=vram_gb < 2.0,
            )
        )
    return gpus


def _detect_gpus(ram_total_gb: float) -> list[GPUInfo]:
    sys_name = platform.system()
    arch = platform.machine().lower()

    if sys_name == "Darwin" and arch in {"arm64", "aarch64"}:
        # Apple Silicon unified memory: Metal can safely use ~70% of system RAM
        metal_budget = round(ram_total_gb * 0.70, 2)
        return [
            GPUInfo(
                name="Apple Silicon Unified GPU",
                vendor="apple",
                vram_total_gb=metal_budget,
                vram_free_gb=round(metal_budget * 0.85, 2),
                backend="metal",
                is_integrated=True,
            )
        ]

    gpus: list[GPUInfo] = _detect_nvidia_gpus()
    nvidia_names = {g.name.lower() for g in gpus}

    if sys_name == "Windows":
        for reg_gpu in _detect_windows_registry_gpus():
            if reg_gpu.vendor == "nvidia" and nvidia_names:
                continue
            gpus.append(reg_gpu)
    elif sys_name == "Linux":
        gpus.extend(_detect_linux_drm_gpus())

    return gpus


def compute_safe_ram_budget_gb(ram_total_gb: float, ram_available_gb: float) -> float:
    """Compute a conservative RAM budget that strictly avoids OS swap thrashing."""
    if ram_total_gb <= 4.5:
        os_reserve = 1.5
    elif ram_total_gb <= 8.5:
        os_reserve = 2.4
    elif ram_total_gb <= 16.5:
        os_reserve = 3.5
    else:
        os_reserve = 4.5

    max_from_total = max(0.8, ram_total_gb - os_reserve)
    # Never exceed 85% of currently free RAM so active desktop apps don't get swapped out.
    max_from_avail = max(0.8, ram_available_gb * 0.85)
    return round(min(max_from_total, max_from_avail), 2)


def classify_hardware_tier(
    ram_total_gb: float,
    dedicated_vram_gb: float,
    best_backend: BackendType,
) -> HardwareTier:
    """Classify host into a clear sizing tier."""
    if best_backend == "metal":
        if ram_total_gb >= 48:
            return "enthusiast"
        if ram_total_gb >= 24:
            return "high"
        if ram_total_gb >= 15:
            return "mid"
        return "low"

    if dedicated_vram_gb >= 20.0 or ram_total_gb >= 48.0:
        return "enthusiast"
    if dedicated_vram_gb >= 10.0 or ram_total_gb >= 24.0:
        return "high"
    if dedicated_vram_gb >= 5.5 or ram_total_gb >= 14.0:
        return "mid"
    if ram_total_gb >= 6.5:
        return "low"
    return "ultra_low"


def choose_best_backend(gpus: list[GPUInfo]) -> tuple[BackendType, float]:
    """Select the most effective inference backend and its usable VRAM."""
    if not gpus:
        return "cpu", 0.0

    # Prefer CUDA discrete GPU with >= 3.5 GB VRAM
    cuda_gpus = [g for g in gpus if g.backend == "cuda" and g.vram_total_gb >= 3.5]
    if cuda_gpus:
        best = max(cuda_gpus, key=lambda g: g.vram_total_gb)
        return "cuda", best.vram_total_gb

    # Apple Silicon Metal
    metal_gpus = [g for g in gpus if g.backend == "metal"]
    if metal_gpus:
        best = max(metal_gpus, key=lambda g: g.vram_total_gb)
        return "metal", best.vram_total_gb

    # Discrete AMD/Intel GPU with Vulkan (>= 3.5 GB)
    vulkan_discrete = [
        g for g in gpus if g.backend == "vulkan" and not g.is_integrated and g.vram_total_gb >= 3.5
    ]
    if vulkan_discrete:
        best = max(vulkan_discrete, key=lambda g: g.vram_total_gb)
        return "vulkan", best.vram_total_gb

    return "cpu", 0.0


def recommended_cpu_threads(physical_cores: int, logical_cores: int) -> int:
    """Pick CPU thread count that maximizes throughput without freezing desktop UI."""
    cores = max(1, physical_cores or logical_cores or 1)
    if cores >= 8:
        return cores - 2
    if cores >= 4:
        return cores - 1
    return cores


def detect_hardware() -> HardwareProfile:
    """Inspect the current machine and return a validated HardwareProfile."""
    vm = psutil.virtual_memory()
    try:
        swap_total_gb = round(psutil.swap_memory().total / (1024**3), 2)
    except Exception:
        # Windows performance counters (PDH) can be disabled on some hosts
        swap_total_gb = 0.0

    ram_total_gb = round(vm.total / (1024**3), 2)
    ram_available_gb = round(vm.available / (1024**3), 2)

    physical_cores = psutil.cpu_count(logical=False) or os.cpu_count() or 1
    logical_cores = psutil.cpu_count(logical=True) or physical_cores
    has_avx2, has_avx512 = _detect_cpu_simd()

    gpus = _detect_gpus(ram_total_gb)
    best_backend, dedicated_vram_gb = choose_best_backend(gpus)
    safe_ram_budget = compute_safe_ram_budget_gb(ram_total_gb, ram_available_gb)
    tier = classify_hardware_tier(ram_total_gb, dedicated_vram_gb, best_backend)

    return HardwareProfile(
        os_name=platform.system(),
        arch=platform.machine(),
        cpu_brand=_detect_cpu_brand(),
        cpu_cores_physical=physical_cores,
        cpu_cores_logical=logical_cores,
        has_avx2=has_avx2,
        has_avx512=has_avx512,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_available_gb,
        swap_total_gb=swap_total_gb,
        gpus=gpus,
        best_backend=best_backend,
        dedicated_vram_gb=dedicated_vram_gb,
        safe_ram_budget_gb=safe_ram_budget,
        tier=tier,
        recommended_threads=recommended_cpu_threads(physical_cores, logical_cores),
    )
