"""Tests for hardware sizing and swap-safe GGUF catalog planning."""

from __future__ import annotations

from tico_llm.core.catalog import (
    estimate_kv_cache_gb,
    get_model,
    plan_for_model,
    recommend_model,
)
from tico_llm.core.hardware import (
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


def test_every_model_is_pinned_to_a_commit_and_a_digest() -> None:
    """An unpinned entry silently weakens every download that uses it.

    ``hf_revision`` interpolates into HuggingFace's ``/resolve/`` path, so
    ``main`` lets the repository serve different bytes tomorrow under the same
    URL; and without ``sha256`` the runtime falls back to whatever digest the
    origin advertises at download time, which cannot detect substitution *at*
    the origin. The two are checked together because pinning only the digest
    turns a legitimate upstream update into a refused download for everyone.

    Run ``python scripts/sync_model_digests.py`` to fix a failure here.
    """
    from tico_llm.core.catalog import CATALOG
    from tico_llm.core.verify import is_sha256

    for model in CATALOG:
        assert is_sha256(model.sha256), f"{model.id}: sha256 ausente ou malformado"
        assert model.hf_revision != "main", f"{model.id}: hf_revision ainda e mutavel"
        assert len(model.hf_revision) == 40, (
            f"{model.id}: hf_revision deve ser um commit SHA completo"
        )


def test_catalog_filenames_look_like_single_files() -> None:
    """Sharded quantizations are not downloadable by this runtime.

    Three entries once pointed at ``*-q4_k_m.gguf`` in repositories that only
    publish that quantization split across shards, so the download 404'd for
    every user who picked a 7B or larger model. The downloader fetches exactly
    one file, so a shard suffix in the catalog is always a mistake.
    """
    import re

    from tico_llm.core.catalog import CATALOG

    shard = re.compile(r"-\d{5}-of-\d{5}\.gguf$")
    for model in CATALOG:
        assert not shard.search(model.hf_filename), (
            f"{model.id}: {model.hf_filename} e um shard; use um repositorio "
            "que publique o arquivo unico"
        )


def _cuda_gpu(vram: float) -> GPUInfo:
    return GPUInfo(
        name=f"NVIDIA Test {vram:.0f} GB",
        vendor="nvidia",
        vram_total_gb=vram,
        vram_free_gb=vram - 0.5,
        backend="cuda",
        is_integrated=False,
    )


def test_plenty_of_ram_and_little_vram_is_not_offered_the_32b() -> None:
    """Fitting in memory and being usable are different questions.

    On 48 GB of RAM with a 4 GB card the 32B passes ``fits_safely``: the
    weights do fit. Only 6 of its 64 layers reach the GPU, so ~18 GB of
    weights stay in CPU and every token has to read them, which is a pace
    nobody waits for. The recommender used to return exactly that.
    """
    hw = _make_hw(ram_total=48.0, ram_avail=40.0, gpus=[_cuda_gpu(4.0)], cores=8)

    m32 = get_model("qwen2.5-32b-q4")
    assert m32 is not None
    plan32 = plan_for_model(m32, hw)
    assert plan32.fits_safely is True, "o 32B cabe - nao e esse o motivo de ser recusado"
    assert plan32.speed_class == "slow"

    rec = recommend_model(hw)
    assert rec.model.id != "qwen2.5-32b-q4"
    assert rec.speed_class != "slow"


def test_cpu_only_host_prefers_a_moderate_model_over_a_slow_one() -> None:
    """With no GPU at all, 48 GB of RAM still must not buy the biggest model."""
    hw = _make_hw(ram_total=48.0, ram_avail=40.0, cores=8)
    rec = recommend_model(hw)

    assert rec.n_gpu_layers == 0
    assert rec.speed_class in {"fast", "moderate"}
    assert rec.model.params_b <= 8.0


def test_full_gpu_offload_still_earns_the_largest_model() -> None:
    """The floor must not punish hardware that can actually run a 32B.

    24 GB of VRAM takes the whole model, leaving nothing in CPU, so the plan
    is fast and the recommender should pick the highest quality available.
    """
    hw = _make_hw(ram_total=64.0, ram_avail=52.0, gpus=[_cuda_gpu(24.0)], cores=16)
    rec = recommend_model(hw)

    assert rec.model.id == "qwen2.5-32b-q4"
    assert rec.n_gpu_layers >= 999
    assert rec.speed_class == "fast"


def test_speed_class_follows_the_weights_left_in_cpu() -> None:
    from tico_llm.core.catalog import _cpu_resident_gb, _speed_class

    m7 = get_model("qwen2.5-7b-q4")
    assert m7 is not None

    # Full offload leaves nothing for the CPU to read.
    assert _cpu_resident_gb(m7, 999) == 0.0
    assert _speed_class(m7, 999) == "fast"

    # No offload: the whole 4.68 GB is read from RAM on every token.
    assert _cpu_resident_gb(m7, 0) == m7.size_gb
    assert _speed_class(m7, 0) == "moderate"

    m32 = get_model("qwen2.5-32b-q4")
    assert m32 is not None
    assert _speed_class(m32, 0) == "slow"
    # A handful of layers on the GPU does not rescue a 20 GB model.
    assert _speed_class(m32, 6) == "slow"


def test_floor_falls_back_instead_of_refusing_to_recommend(monkeypatch) -> None:
    """When every safe plan is slow, the best one is still returned.

    The floor is a preference, not a filter that can come up empty: a host
    where nothing is fast must still get a model, not an exception.
    """
    import tico_llm.core.catalog as catalog

    monkeypatch.setattr(catalog, "_FAST_CPU_GB", -1.0)
    monkeypatch.setattr(catalog, "_MODERATE_CPU_GB", -1.0)

    hw = _make_hw(ram_total=48.0, ram_avail=40.0, cores=8)
    rec = recommend_model(hw)

    assert rec.speed_class == "slow"
    assert rec.model.id == "qwen2.5-32b-q4", "sem piso aplicavel, vence a maior qualidade"
