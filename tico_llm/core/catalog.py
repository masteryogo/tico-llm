"""Curated GGUF model catalog and swap-safe runtime planner (1B to 32B+)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from tico_llm.core.hardware import HardwareProfile

ModelRole = Literal["chat", "code", "embedding"]
KVCacheType = Literal["f16", "q8_0", "q4_0"]
SpeedClass = Literal["fast", "moderate", "slow"]

_KV_BYTES_PER_ELEMENT: dict[KVCacheType, float] = {
    "f16": 2.0,
    "q8_0": 1.0625,  # 8-bit + block scale overhead
    "q4_0": 0.5625,  # 4-bit + block scale overhead
}


class ModelSpec(BaseModel):
    """Metadata for a curated GGUF model."""

    id: str
    display_name: str
    params_b: float = Field(gt=0.0)
    quant: str
    size_gb: float = Field(gt=0.0)
    hf_repo: str
    hf_filename: str
    role: ModelRole = "chat"
    # Architecture parameters used for exact KV-cache memory estimation
    n_layers: int = Field(ge=1)
    n_kv_heads: int = Field(ge=1)
    head_dim: int = Field(ge=16)
    max_context: int = Field(ge=512)
    quality_score: int = Field(ge=1, le=100)
    notes: str = ""
    #: Pinned HuggingFace revision. ``main`` is mutable, so a commit SHA here
    #: makes the download reproducible.
    hf_revision: str = "main"
    #: Known SHA-256 of the GGUF file, verified after download when set.
    sha256: str | None = None

    @property
    def download_url(self) -> str:
        return (
            f"https://huggingface.co/{self.hf_repo}/resolve/"
            f"{self.hf_revision}/{self.hf_filename}"
        )


class ModelRuntimePlan(BaseModel):
    """Exact llama-server runtime parameters computed to prevent swap/OOM."""

    model: ModelSpec
    fits_safely: bool
    ctx_size: int
    cache_type_k: KVCacheType
    cache_type_v: KVCacheType
    flash_attn: bool
    n_gpu_layers: int
    threads: int
    batch_size: int
    estimated_kv_gb: float
    estimated_total_gb: float
    estimated_vram_gb: float
    estimated_ram_gb: float
    #: "fast" | "moderate" | "slow" - see _speed_class. Deliberately a class
    #: and not a predicted tok/s: the prediction would need the host's real
    #: memory bandwidth, and a precise-looking number nobody measured is worse
    #: than an honest bucket.
    speed_class: SpeedClass
    reason: str
    warnings: list[str] = Field(default_factory=list)


CATALOG: list[ModelSpec] = [
    ModelSpec(
        id="llama3.2-1b-q4",
        display_name="Llama 3.2 1B Instruct (Q4_K_M)",
        params_b=1.2,
        quant="Q4_K_M",
        size_gb=0.81,
        hf_repo="bartowski/Llama-3.2-1B-Instruct-GGUF",
        hf_filename="Llama-3.2-1B-Instruct-Q4_K_M.gguf",
        role="chat",
        n_layers=16,
        n_kv_heads=8,
        head_dim=64,
        max_context=8192,
        quality_score=48,
        notes="Ultra-leve para PCs de 4 GB RAM com navegador aberto.",
        hf_revision="067b946cf014b7c697f3654f621d577a3e3afd1c",
        sha256="6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83",
    ),
    ModelSpec(
        id="qwen2.5-1.5b-q4",
        display_name="Qwen 2.5 1.5B Instruct (Q4_K_M)",
        params_b=1.5,
        quant="Q4_K_M",
        size_gb=1.12,
        hf_repo="Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        hf_filename="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        role="chat",
        n_layers=28,
        n_kv_heads=2,
        head_dim=128,
        max_context=8192,
        quality_score=58,
        notes="Excelente portugues e raciocinio basico em PCs de 4 GB RAM.",
        hf_revision="91cad51170dc346986eccefdc2dd33a9da36ead9",
        sha256="6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    ModelSpec(
        id="qwen2.5-3b-q4",
        display_name="Qwen 2.5 3B Instruct (Q4_K_M)",
        params_b=3.1,
        quant="Q4_K_M",
        size_gb=2.10,
        hf_repo="Qwen/Qwen2.5-3B-Instruct-GGUF",
        hf_filename="qwen2.5-3b-instruct-q4_k_m.gguf",
        role="chat",
        n_layers=36,
        n_kv_heads=2,
        head_dim=128,
        max_context=16384,
        quality_score=68,
        notes="Melhor equilibrio qualidade/velocidade para notebooks de 8 GB RAM.",
        hf_revision="7dabda4d13d513e3e842b20f0d435c732f172cbe",
        sha256="626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d",
    ),
    ModelSpec(
        id="gemma3-4b-q4",
        display_name="Gemma 3 4B Instruct (Q4_K_M)",
        params_b=4.3,
        quant="Q4_K_M",
        size_gb=2.49,
        hf_repo="bartowski/google_gemma-3-4b-it-GGUF",
        hf_filename="google_gemma-3-4b-it-Q4_K_M.gguf",
        role="chat",
        n_layers=34,
        n_kv_heads=4,
        head_dim=256,
        max_context=16384,
        quality_score=74,
        notes="Forte em redacao e instrucoes para PCs de 8 GB RAM folgados ou GPU 4-6 GB.",
        hf_revision="71506238f970075ca85125cd749c28b1b0eee84e",
        sha256="4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94",
    ),
    ModelSpec(
        id="qwen3-4b-q4",
        display_name="Qwen 3 4B Hybrid Thinking (Q4_K_M)",
        params_b=4.0,
        quant="Q4_K_M",
        size_gb=2.50,
        hf_repo="Qwen/Qwen3-4B-GGUF",
        hf_filename="Qwen3-4B-Q4_K_M.gguf",
        role="chat",
        n_layers=36,
        n_kv_heads=8,
        head_dim=128,
        max_context=32768,
        quality_score=78,
        notes=(
            "Suporte nativo a hybrid thinking (/think e /no_think) "
            "para PCs de 8 GB RAM ou GPU 4-6 GB."
        ),
        hf_revision="bc640142c66e1fdd12af0bd68f40445458f3869b",
        sha256="7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
    ),
    ModelSpec(
        id="qwen2.5-7b-q4",
        display_name="Qwen 2.5 7B Instruct (Q4_K_M)",
        params_b=7.6,
        quant="Q4_K_M",
        size_gb=4.68,
        hf_repo="bartowski/Qwen2.5-7B-Instruct-GGUF",
        hf_filename="Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        role="chat",
        n_layers=28,
        n_kv_heads=4,
        head_dim=128,
        max_context=32768,
        quality_score=82,
        notes="Padrao ouro para 16 GB RAM ou GPUs de 6-8 GB VRAM.",
        hf_revision="8911e8a47f92bac19d6f5c64a2e2095bd2f7d031",
        sha256="65b8fcd92af6b4fefa935c625d1ac27ea29dcb6ee14589c55a8f115ceaaa1423",
    ),
    ModelSpec(
        id="qwen3-8b-q4",
        display_name="Qwen 3 8B Hybrid Thinking (Q4_K_M)",
        params_b=8.0,
        quant="Q4_K_M",
        size_gb=5.03,
        hf_repo="Qwen/Qwen3-8B-GGUF",
        hf_filename="Qwen3-8B-Q4_K_M.gguf",
        role="chat",
        n_layers=36,
        n_kv_heads=8,
        head_dim=128,
        max_context=32768,
        quality_score=86,
        notes="Raciocinio hibrido nativo e tool calling forte para 16 GB RAM ou GPUs de 8 GB VRAM.",
        hf_revision="7c41481f57cb95916b40956ab2f0b139b296d974",
        sha256="d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    ),
    ModelSpec(
        id="qwen2.5-coder-7b-q4",
        display_name="Qwen 2.5 Coder 7B Instruct (Q4_K_M)",
        params_b=7.6,
        quant="Q4_K_M",
        size_gb=4.68,
        hf_repo="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
        hf_filename="qwen2.5-coder-7b-instruct-q4_k_m.gguf",
        role="code",
        n_layers=28,
        n_kv_heads=4,
        head_dim=128,
        max_context=32768,
        quality_score=84,
        notes="Especializado em programacao para 16 GB RAM ou GPUs de 8 GB VRAM.",
        hf_revision="13fb94bfda8c8cf22497dc57b78f391a9acb426a",
        sha256="509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c",
    ),
    ModelSpec(
        id="qwen2.5-14b-q4",
        display_name="Qwen 2.5 14B Instruct (Q4_K_M)",
        params_b=14.8,
        quant="Q4_K_M",
        size_gb=9.00,
        hf_repo="bartowski/Qwen2.5-14B-Instruct-GGUF",
        hf_filename="Qwen2.5-14B-Instruct-Q4_K_M.gguf",
        role="chat",
        n_layers=48,
        n_kv_heads=8,
        head_dim=128,
        max_context=32768,
        quality_score=90,
        notes="Alta capacidade para 24-32 GB RAM ou GPUs de 12-16 GB VRAM.",
        hf_revision="05244aa5d871c661c80082a15d3bce44714d068d",
        sha256="e47ad95dad6ff848b431053b375adb5d39321290ea2c638682577dafca87c008",
    ),
    ModelSpec(
        id="qwen2.5-32b-q4",
        display_name="Qwen 2.5 32B Instruct (Q4_K_M)",
        params_b=32.8,
        quant="Q4_K_M",
        size_gb=19.85,
        hf_repo="bartowski/Qwen2.5-32B-Instruct-GGUF",
        hf_filename="Qwen2.5-32B-Instruct-Q4_K_M.gguf",
        role="chat",
        n_layers=64,
        n_kv_heads=8,
        head_dim=128,
        max_context=32768,
        quality_score=96,
        notes="Nivel frontier local para 32-48+ GB RAM ou GPUs de 24 GB VRAM.",
        hf_revision="2116cbb385b8ce3a4d28cf3bf1cd2039a55821a6",
        sha256="2e5f6daea180dbc59f65a40641e94d3973b5dbaa32b3c0acf54647fa874e519e",
    ),
    ModelSpec(
        id="nomic-embed-text-v1.5-q8",
        display_name="Nomic Embed Text v1.5 (Q8_0)",
        params_b=0.14,
        quant="Q8_0",
        size_gb=0.15,
        hf_repo="nomic-ai/nomic-embed-text-v1.5-GGUF",
        hf_filename="nomic-embed-text-v1.5.Q8_0.gguf",
        role="embedding",
        n_layers=12,
        n_kv_heads=12,
        head_dim=64,
        max_context=2048,
        quality_score=80,
        notes="Embeddings leves (~150 MB) para busca semantica hibrida no RAG local.",
        hf_revision="0188c9bf409793f810680a5a431e7b899c46104c",
        sha256="3e24342164b3d94991ba9692fdc0dd08e3fd7362e0aacc396a9a5c54a544c3b7",
    ),
]

CATALOG_BY_ID: dict[str, ModelSpec] = {m.id: m for m in CATALOG}


def list_models(role: ModelRole | None = None) -> list[ModelSpec]:
    if role is None:
        return list(CATALOG)
    return [m for m in CATALOG if m.role == role]


def get_model(model_id: str) -> ModelSpec | None:
    return CATALOG_BY_ID.get(model_id)


def estimate_kv_cache_gb(
    model: ModelSpec,
    ctx_size: int,
    cache_type_k: KVCacheType = "q8_0",
    cache_type_v: KVCacheType = "q8_0",
) -> float:
    """Estimate exact KV cache footprint in GiB for given context and quantization."""
    elems_per_token = model.n_layers * model.n_kv_heads * model.head_dim
    bytes_k = elems_per_token * ctx_size * _KV_BYTES_PER_ELEMENT[cache_type_k]
    bytes_v = elems_per_token * ctx_size * _KV_BYTES_PER_ELEMENT[cache_type_v]
    return round((bytes_k + bytes_v) / (1024**3), 3)


def _runtime_overhead_gb(model: ModelSpec) -> float:
    """Compute scratchpad + llama-server process overhead in GiB."""
    return round(0.32 + min(0.6, model.size_gb * 0.04), 2)


def _choose_kv_and_context(
    model: ModelSpec,
    effective_budget_gb: float,
    tier: str,
) -> tuple[int, KVCacheType, KVCacheType]:
    """Select the largest safe context window and KV quantization within budget."""
    if model.role == "embedding":
        return min(2048, model.max_context), "f16", "f16"

    overhead = _runtime_overhead_gb(model)
    remaining = effective_budget_gb - model.size_gb - overhead

    # Candidate pairs ordered from highest quality/context to most memory-frugal
    tier_max_ctx = {
        "ultra_low": 2048,
        "low": 4096,
        "mid": 8192,
        "high": 16384,
        "enthusiast": 16384,
    }.get(tier, 4096)

    max_ctx = min(model.max_context, tier_max_ctx)
    candidates: list[tuple[int, KVCacheType, KVCacheType]] = []
    for ctx in (16384, 8192, 4096, 2048, 1024):
        if ctx > max_ctx:
            continue
        if tier in {"high", "enthusiast"}:
            candidates.append((ctx, "q8_0", "q8_0"))
            candidates.append((ctx, "q8_0", "q4_0"))
        elif tier == "mid":
            candidates.append((ctx, "q8_0", "q8_0"))
            candidates.append((ctx, "q4_0", "q4_0"))
        else:
            # 4-8 GB PCs: prefer quantized KV cache immediately to protect RAM
            candidates.append((ctx, "q8_0", "q4_0"))
            candidates.append((ctx, "q4_0", "q4_0"))

    for ctx, ck, cv in candidates:
        if estimate_kv_cache_gb(model, ctx, ck, cv) <= remaining:
            return ctx, ck, cv

    return 1024, "q4_0", "q4_0"


# Weights left in CPU memory, in GB. Generation reads every active weight once
# per token, so this is what sets the floor on latency, and it is the honest
# proxy available here: a tok/s figure would need the host's real memory
# bandwidth, which nothing measures. The thresholds split the catalog where it
# already clusters - 4.68 GB for a 7B against 9.00 GB for a 14B on CPU.
_FAST_CPU_GB = 2.5
_MODERATE_CPU_GB = 6.0


def _cpu_resident_gb(model: ModelSpec, n_gpu_layers: int) -> float:
    """How much of the weights stays in system RAM under this offload plan."""
    if n_gpu_layers >= 999:
        return 0.0
    offloaded = min(n_gpu_layers, model.n_layers) / max(1, model.n_layers)
    return round(model.size_gb * (1.0 - offloaded), 2)


def _speed_class(model: ModelSpec, n_gpu_layers: int) -> SpeedClass:
    """Bucket a plan by responsiveness, from the weights it leaves in CPU."""
    cpu_gb = _cpu_resident_gb(model, n_gpu_layers)
    if cpu_gb <= _FAST_CPU_GB:
        return "fast"
    if cpu_gb <= _MODERATE_CPU_GB:
        return "moderate"
    return "slow"


def plan_for_model(model: ModelSpec, hw: HardwareProfile) -> ModelRuntimePlan:
    """Build a safe llama-server execution plan for a specific model on this hardware."""
    warnings: list[str] = []

    # Usable VRAM after keeping display/driver headroom
    usable_vram = 0.0
    if hw.has_gpu_acceleration:
        vram_reserve = 0.7 if hw.best_backend != "metal" else 0.5
        usable_vram = max(0.0, hw.dedicated_vram_gb - vram_reserve)

    # Effective combined memory budget:
    # - Apple Silicon shares RAM and Metal memory (do NOT double count!)
    # - Discrete GPU adds VRAM alongside host RAM
    if hw.best_backend == "metal":
        effective_budget = min(hw.safe_ram_budget_gb, hw.dedicated_vram_gb)
    else:
        effective_budget = hw.safe_ram_budget_gb + usable_vram

    ctx_size, ck, cv = _choose_kv_and_context(model, effective_budget, hw.tier)
    kv_gb = estimate_kv_cache_gb(model, ctx_size, ck, cv)
    overhead = _runtime_overhead_gb(model)
    total_needed = round(model.size_gb + kv_gb + overhead, 2)

    # Decide GPU offloading (n_gpu_layers)
    n_gpu_layers = 0
    est_vram = 0.0
    est_ram = total_needed

    if hw.has_gpu_acceleration and usable_vram > 0.5:
        if total_needed <= usable_vram:
            n_gpu_layers = 999  # full offload
            est_vram = total_needed
            est_ram = 0.35 if hw.best_backend != "metal" else total_needed
        elif hw.best_backend != "metal":
            # Partial offload: reserve KV + scratch in VRAM if possible, offload fitting layers
            vram_for_weights = max(0.0, usable_vram - kv_gb - 0.35)
            per_layer_gb = model.size_gb / max(1, model.n_layers)
            offloadable = min(model.n_layers, math.floor(vram_for_weights / per_layer_gb))
            if offloadable >= 2:
                n_gpu_layers = offloadable
                offloaded_gb = round(offloadable * per_layer_gb + kv_gb + 0.35, 2)
                est_vram = min(usable_vram, offloaded_gb)
                est_ram = round(max(0.4, total_needed - est_vram), 2)
            else:
                warnings.append("VRAM insuficiente para offload parcial; rodando em CPU.")

    if hw.best_backend == "metal":
        fits_safely = total_needed <= effective_budget
    else:
        fits_safely = (est_ram <= hw.safe_ram_budget_gb) and (total_needed <= effective_budget)

    if not fits_safely:
        warnings.append(
            f"Memoria estimada ({total_needed:.2f} GB) excede o limite seguro "
            f"({effective_budget:.2f} GB) e pode causar swap."
        )

    # Batch size scaled conservatively for low-RAM PCs
    batch_size = 256 if hw.tier in {"ultra_low", "low"} else 512
    flash_attn = (ck != "f16") or (cv != "f16") or (n_gpu_layers > 0)

    offload_desc = (
        "GPU total"
        if n_gpu_layers >= 999
        else (
            f"hibrido ({n_gpu_layers}/{model.n_layers} camadas na GPU)"
            if n_gpu_layers > 0
            else "CPU"
        )
    )
    speed_class = _speed_class(model, n_gpu_layers)
    speed_desc = {"fast": "rapido", "moderate": "moderado", "slow": "lento"}[speed_class]
    reason = (
        f"Tier {hw.tier} | {offload_desc} | {speed_desc} | ctx={ctx_size} | "
        f"KV={ck}/{cv} | est={total_needed:.2f} GB "
        f"(limite seguro {effective_budget:.2f} GB)"
    )

    return ModelRuntimePlan(
        model=model,
        fits_safely=fits_safely,
        ctx_size=ctx_size,
        cache_type_k=ck,
        cache_type_v=cv,
        flash_attn=flash_attn,
        n_gpu_layers=n_gpu_layers,
        threads=hw.recommended_threads,
        batch_size=batch_size,
        estimated_kv_gb=kv_gb,
        estimated_total_gb=total_needed,
        estimated_vram_gb=round(est_vram, 2),
        estimated_ram_gb=round(est_ram, 2),
        speed_class=speed_class,
        reason=reason,
        warnings=warnings,
    )


def recommend_model(
    hw: HardwareProfile,
    prefer_coding: bool = False,
) -> ModelRuntimePlan:
    """Pick the highest-quality local model that fits safely without swap."""
    candidates = [m for m in CATALOG if m.role in ({"code", "chat"} if prefer_coding else {"chat"})]

    plans = [plan_for_model(m, hw) for m in candidates]
    safe_plans = [p for p in plans if p.fits_safely]

    if safe_plans:
        # Fitting in memory and being usable are different questions. A 32B
        # leaves ~18 GB of weights in CPU on a 48 GB host: it "fits safely" and
        # answers at a pace nobody waits for. This floor drops those plans
        # unless nothing else is available.
        #
        # gpu_bonus used to carry the same intent and never ran: quality_score
        # is unique per catalogued model, so the first element of the ranking
        # tuple never tied and the rest was dead code.
        interactive = [p for p in safe_plans if p.speed_class != "slow"]
        pool = interactive or safe_plans

        def _rank(plan: ModelRuntimePlan) -> int:
            # Prefer the coding model when prefer_coding=True and quality is close
            code_bonus = 3 if (prefer_coding and plan.model.role == "code") else 0
            return plan.model.quality_score + code_bonus

        return max(pool, key=_rank)

    # Absolute fallback on extremely constrained systems (<3 GB free): smallest model
    smallest = min(candidates, key=lambda m: m.size_gb)
    return plan_for_model(smallest, hw)
