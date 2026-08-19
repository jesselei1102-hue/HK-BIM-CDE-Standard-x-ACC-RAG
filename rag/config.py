"""本地 RAG 的集中配置。

默认值针对 ``output/DOCS`` 语料设计。常用参数可通过环境变量覆盖，
无需修改代码；路径型环境变量既支持绝对路径，也支持项目根目录下的
相对路径。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} 必须是整数，当前值为 {value!r}") from exc


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} 必须是数字，当前值为 {value!r}") from exc


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if value is None:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


@dataclass(frozen=True)
class CorpusConfig:
    source_dir: Path = PROJECT_ROOT / "output" / "DOCS"
    file_glob: str = "DOCS_help_*.md"
    product: str = "DOCS"


@dataclass(frozen=True)
class ModelConfig:
    ollama_host: str = "http://127.0.0.1:11434"
    embedding_model: str = "qwen3-embedding:0.6b"
    generation_model: str = "qwen3.5:4b"
    embedding_batch_size: int = 32
    request_timeout_seconds: float = 120.0
    # Generation only. Embedding always uses Ollama (existing Chroma vectors).
    llm_backend: str = "ollama"  # ollama | omlx
    openai_base_url: str = "http://127.0.0.1:8000/v1"
    openai_api_key: str = "omlx"


def model_config_from_env() -> ModelConfig:
    """Shared model env for Docs / HK / Playbook tracks."""
    backend = os.getenv("RAG_LLM_BACKEND", "ollama").strip().lower()
    if backend in {"mlx", "openai"}:
        backend = "omlx"
    if backend not in {"ollama", "omlx"}:
        raise ValueError("RAG_LLM_BACKEND 必须是 ollama 或 omlx")
    return ModelConfig(
        ollama_host=os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"),
        embedding_model=os.getenv("RAG_EMBEDDING_MODEL", "qwen3-embedding:0.6b"),
        generation_model=os.getenv("RAG_LLM_MODEL", "qwen3.5:4b"),
        embedding_batch_size=_env_int("RAG_EMBEDDING_BATCH_SIZE", 32),
        request_timeout_seconds=_env_float("RAG_REQUEST_TIMEOUT", 120.0),
        llm_backend=backend,
        openai_base_url=os.getenv(
            "RAG_OPENAI_BASE_URL", "http://127.0.0.1:8000/v1"
        ),
        openai_api_key=os.getenv("RAG_OPENAI_API_KEY", "omlx"),
    )


@dataclass(frozen=True)
class ChunkConfig:
    target_tokens: int = 600
    overlap_tokens: int = 100
    minimum_tokens: int = 40


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class RetrievalConfig:
    vector_candidates: int = 12
    lexical_candidates: int = 12
    top_k: int = 3
    rrf_k: int = 60
    maximum_context_tokens: int = 2_000
    minimum_vector_similarity: float = 0.55
    # NLP 粗筛：BM25 先缩小候选池，再做向量/混合检索
    nlp_coarse_enabled: bool = True
    nlp_coarse_candidates: int = 80
    # NLP 特征精排：在 RRF 后重打分，减少无效上下文进 LLM
    nlp_rerank_enabled: bool = True
    # 粗筛后预取更多混合候选，再由精排压缩到 top_k
    hybrid_prefetch: int = 12


@dataclass(frozen=True)
class SemanticRouterConfig:
    mode: str = "on"  # on | shadow | off — Phase 2: semantic track authoritative
    routes_path: Path = PROJECT_ROOT / "knowledge" / "orchestrator_routes.jsonl"
    route_top_k: int = 12
    min_capability_sim: float = 0.52
    min_capability_margin: float = 0.04
    min_capability_null_sim: float = 0.50
    min_track_signal_sim: float = 0.48
    max_latency_ms: float = 150.0
    pin_min_top1_sim: float = 0.55


@dataclass(frozen=True)
class QueryKBConfig:
    enabled: bool = True
    kb_path: Path = PROJECT_ROOT / "knowledge" / "query_kb.jsonl"
    short_query_max_chars: int = 16
    trigger_sim: float = 0.55
    require_sim_improvement: bool = True
    target_url_boost: float = 0.25
    contains_max_length_delta: int = 4
    route_top_k: int = 5
    min_route_sim: float = 0.42


@dataclass(frozen=True)
class StorageConfig:
    data_dir: Path = PROJECT_ROOT / ".rag_data"
    collection_name: str = "autodesk_docs"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def chunks_path(self) -> Path:
        return self.data_dir / "chunks.jsonl"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "manifest.json"

    @property
    def kb_chroma_dir(self) -> Path:
        return self.data_dir / "kb_chroma"

    @property
    def kb_collection_name(self) -> str:
        return "autodesk_docs_kb_route"

    @property
    def kb_manifest_path(self) -> Path:
        return self.data_dir / "kb_route_manifest.json"

    @property
    def orchestrator_chroma_dir(self) -> Path:
        return self.data_dir / "orchestrator_chroma"

    @property
    def orchestrator_collection_name(self) -> str:
        return "orchestrator_routes"

    @property
    def orchestrator_manifest_path(self) -> Path:
        return self.data_dir / "orchestrator_route_manifest.json"


@dataclass(frozen=True)
class AppConfig:
    corpus: CorpusConfig = field(default_factory=CorpusConfig)
    models: ModelConfig = field(default_factory=ModelConfig)
    chunks: ChunkConfig = field(default_factory=ChunkConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    query_kb: QueryKBConfig = field(default_factory=QueryKBConfig)
    semantic_router: SemanticRouterConfig = field(default_factory=SemanticRouterConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    suggest_followups: bool = True
    suggest_followups_count: int = 3

    def validate(self) -> None:
        if not self.corpus.source_dir.is_dir():
            raise ValueError(f"语料目录不存在：{self.corpus.source_dir}")
        if self.chunks.target_tokens <= 0:
            raise ValueError("RAG_CHUNK_TOKENS 必须大于 0")
        if not 0 <= self.chunks.overlap_tokens < self.chunks.target_tokens:
            raise ValueError("RAG_CHUNK_OVERLAP 必须大于等于 0 且小于 chunk 大小")
        if self.chunks.minimum_tokens <= 0:
            raise ValueError("RAG_MIN_CHUNK_TOKENS 必须大于 0")
        if self.retrieval.top_k <= 0:
            raise ValueError("RAG_TOP_K 必须大于 0")
        if self.retrieval.maximum_context_tokens <= 0:
            raise ValueError("RAG_MAX_CONTEXT_TOKENS 必须大于 0")
        if not 0 <= self.retrieval.minimum_vector_similarity <= 1:
            raise ValueError("RAG_MIN_SIMILARITY 必须位于 0 到 1 之间")
        if self.retrieval.nlp_coarse_candidates <= 0:
            raise ValueError("RAG_NLP_COARSE_CANDIDATES 必须大于 0")
        if self.retrieval.hybrid_prefetch <= 0:
            raise ValueError("RAG_HYBRID_PREFETCH 必须大于 0")
        if self.query_kb.short_query_max_chars <= 0:
            raise ValueError("KB_SHORT_QUERY_MAX_CHARS 必须大于 0")
        if not 0 <= self.query_kb.trigger_sim <= 1:
            raise ValueError("KB_TRIGGER_SIM 必须位于 0 到 1 之间")
        if self.semantic_router.mode not in {"shadow", "on", "off"}:
            raise ValueError("RAG_SEMANTIC_ROUTER 必须是 shadow、on 或 off")
        if not 0 <= self.semantic_router.min_capability_sim <= 1:
            raise ValueError("RAG_SEM_MIN_CAPABILITY_SIM 必须位于 0 到 1 之间")


def get_config() -> AppConfig:
    """从默认值和环境变量构建并验证配置。"""

    config = AppConfig(
        corpus=CorpusConfig(
            source_dir=_env_path(
                "RAG_SOURCE_DIR", PROJECT_ROOT / "output" / "DOCS"
            ),
            file_glob=os.getenv("RAG_FILE_GLOB", "DOCS_help_*.md"),
        ),
        models=model_config_from_env(),
        chunks=ChunkConfig(
            target_tokens=_env_int("RAG_CHUNK_TOKENS", 600),
            overlap_tokens=_env_int("RAG_CHUNK_OVERLAP", 100),
            minimum_tokens=_env_int("RAG_MIN_CHUNK_TOKENS", 40),
        ),
        retrieval=RetrievalConfig(
            vector_candidates=_env_int("RAG_VECTOR_CANDIDATES", 12),
            lexical_candidates=_env_int("RAG_LEXICAL_CANDIDATES", 12),
            top_k=_env_int("RAG_TOP_K", 3),
            rrf_k=_env_int("RAG_RRF_K", 60),
            maximum_context_tokens=_env_int("RAG_MAX_CONTEXT_TOKENS", 2_000),
            minimum_vector_similarity=_env_float("RAG_MIN_SIMILARITY", 0.55),
            nlp_coarse_enabled=_env_bool("RAG_NLP_COARSE", True),
            nlp_coarse_candidates=_env_int("RAG_NLP_COARSE_CANDIDATES", 80),
            nlp_rerank_enabled=_env_bool("RAG_NLP_RERANK", True),
            hybrid_prefetch=_env_int("RAG_HYBRID_PREFETCH", 12),
        ),
        semantic_router=SemanticRouterConfig(
            mode=os.getenv("RAG_SEMANTIC_ROUTER", "on").lower(),
            routes_path=_env_path(
                "RAG_ORCHESTRATOR_ROUTES",
                PROJECT_ROOT / "knowledge" / "orchestrator_routes.jsonl",
            ),
            route_top_k=_env_int("RAG_SEM_ROUTE_TOP_K", 12),
            min_capability_sim=_env_float("RAG_SEM_MIN_CAPABILITY_SIM", 0.52),
            min_capability_margin=_env_float("RAG_SEM_MIN_CAPABILITY_MARGIN", 0.04),
            min_capability_null_sim=_env_float("RAG_SEM_MIN_CAPABILITY_NULL_SIM", 0.50),
            min_track_signal_sim=_env_float("RAG_SEM_MIN_TRACK_SIGNAL_SIM", 0.48),
            max_latency_ms=_env_float("RAG_SEM_MAX_LATENCY_MS", 150.0),
            pin_min_top1_sim=_env_float("RAG_SEM_PIN_MIN_TOP1_SIM", 0.55),
        ),
        query_kb=QueryKBConfig(
            enabled=os.getenv("KB_ENABLED", "true").lower() in {"1", "true", "yes"},
            kb_path=_env_path(
                "KB_PATH", PROJECT_ROOT / "knowledge" / "query_kb.jsonl"
            ),
            short_query_max_chars=_env_int("KB_SHORT_QUERY_MAX_CHARS", 16),
            trigger_sim=_env_float("KB_TRIGGER_SIM", 0.55),
            require_sim_improvement=os.getenv(
                "KB_REQUIRE_SIM_IMPROVEMENT", "true"
            ).lower()
            in {"1", "true", "yes"},
            target_url_boost=_env_float("KB_TARGET_URL_BOOST", 0.25),
            contains_max_length_delta=_env_int("KB_CONTAINS_MAX_LEN_DELTA", 4),
            route_top_k=_env_int("KB_ROUTE_TOP_K", 5),
            min_route_sim=_env_float("KB_MIN_ROUTE_SIM", 0.42),
        ),
        storage=StorageConfig(
            data_dir=_env_path("RAG_DATA_DIR", PROJECT_ROOT / ".rag_data"),
            collection_name=os.getenv("RAG_COLLECTION", "autodesk_docs"),
        ),
        suggest_followups=_env_bool("RAG_SUGGEST_FOLLOWUPS", True),
        suggest_followups_count=_env_int("RAG_SUGGEST_FOLLOWUPS_COUNT", 3),
    )
    config.validate()
    return config
