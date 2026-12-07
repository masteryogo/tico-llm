"""Tests for hardware sizing and swap-safe GGUF catalog planning."""

from __future__ import annotations

from pocketllm.core.catalog import (
    estimate_kv_cache_gb,
    get_model,
    plan_for_model,
    recommend_model,
)
from pocketllm.core.hardware import (
    GPUInfo,
    HardwareProfile,
    choose_best_backend,
    classify_hardware_tier,
    compute_safe_ram_budget_gb,
    detect_hardware,
)


def _make_hw(
    ram_total: float,
    ram_avail: float,
    gpus: list[GPUInfo] | None = None,
    os_name: str = "Windows",
    arch: str = "AMD64",
    cores: int = 4,
) -> HardwareProfile:
    gpu_list = gpus or []
    backend, vram = choose_best_backend(gpu_list)
    budget = compute_safe_ram_budget_gb(ram_total, ram_avail)
    tier = classify_hardware_tier(ram_total, vram, backend)
    return HardwareProfile(
        os_name=os_name,
        arch=arch,
        cpu_brand="Test CPU",
        cpu_cores_physical=cores,
        cpu_cores_logical=cores * 2,
        has_avx2=True,
        has_avx512=False,
        ram_total_gb=ram_total,
        ram_available_gb=ram_avail,
        swap_total_gb=4.0,
        gpus=gpu_list,
        best_backend=backend,
        dedicated_vram_gb=vram,
        safe_ram_budget_gb=budget,
        tier=tier,
        recommended_threads=max(1, cores - 1),
    )


def test_detect_hardware_live_host() -> None:
    hw = detect_hardware()
    assert hw.ram_total_gb > 0
    assert hw.safe_ram_budget_gb > 0
    assert hw.cpu_cores_physical >= 1
    assert hw.recommended_threads >= 1


def test_4gb_ram_pc_selects_tiny_model_without_swap() -> None:
    hw = _make_hw(ram_total=4.0, ram_avail=2.6, cores=2)
    assert hw.tier == "ultra_low"
    rec = recommend_model(hw)
    assert rec.fits_safely is True
    assert rec.model.params_b <= 1.6
    assert rec.ctx_size <= 2048
    assert rec.cache_type_v in {"q4_0", "q8_0"}
    assert rec.flash_attn is True
    assert rec.n_gpu_layers == 0

    # A 7B model must be flagged as unsafe (swap risk) on 4 GB RAM
    m7 = get_model("qwen2.5-7b-q4")
    assert m7 is not None
    plan7 = plan_for_model(m7, hw)
    assert plan7.fits_safely is False
    assert plan7.warnings


def test_8gb_ram_pc_selects_3b_to_4b_safely() -> None:
    hw = _make_hw(ram_total=8.0, ram_avail=5.8, cores=4)
    assert hw.tier == "low"
    rec = recommend_model(hw)
    assert rec.fits_safely is True
    assert 2.5 <= rec.model.params_b <= 4.5
    assert rec.ctx_size <= 4096
    assert rec.estimated_ram_gb <= hw.safe_ram_budget_gb


def test_16gb_ram_with_8gb_cuda_gpu_full_offloads_7b() -> None:
    rtx = GPUInfo(
        name="NVIDIA GeForce RTX 4060",
        vendor="nvidia",
        vram_total_gb=8.0,
        vram_free_gb=7.5,
        backend="cuda",
        is_integrated=False,
    )
    hw = _make_hw(ram_total=16.0, ram_avail=12.0, gpus=[rtx], cores=8)
    assert hw.best_backend == "cuda"
    m7 = get_model("qwen2.5-7b-q4")
    assert m7 is not None
    plan = plan_for_model(m7, hw)
    assert plan.fits_safely is True
    assert plan.n_gpu_layers == 999
    assert plan.estimated_vram_gb <= 7.3


def test_apple_silicon_does_not_double_count_unified_memory() -> None:
    apple = GPUInfo(
        name="Apple Silicon Unified GPU",
        vendor="apple",
        vram_total_gb=11.2,
        vram_free_gb=9.5,
        backend="metal",
        is_integrated=True,
    )
    hw = _make_hw(ram_total=16.0, ram_avail=12.0, gpus=[apple], os_name="Darwin", arch="arm64")
    assert hw.best_backend == "metal"
    # 14B (~9 GB weights + KV + overhead) should fit tightly or be rejected, while 32B must NOT fit
    m32 = get_model("qwen2.5-32b-q4")
    assert m32 is not None
    assert plan_for_model(m32, hw).fits_safely is False


def test_kv_cache_quantization_reduces_memory() -> None:
    model = get_model("qwen2.5-7b-q4")
    assert model is not None
    kv_f16 = estimate_kv_cache_gb(model, 8192, "f16", "f16")
    kv_q8 = estimate_kv_cache_gb(model, 8192, "q8_0", "q8_0")
    kv_q4 = estimate_kv_cache_gb(model, 8192, "q4_0", "q4_0")
    assert kv_f16 > kv_q8 > kv_q4 > 0


def test_safe_ram_budget_never_exceeds_currently_available_ram() -> None:
    budget = compute_safe_ram_budget_gb(ram_total_gb=32.0, ram_available_gb=10.0)
    assert budget <= 8.5
