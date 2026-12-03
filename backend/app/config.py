import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def _db_uri(name: str) -> str:
    user = quote_plus(os.getenv("DB_USER", "root"))
    pw = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "3306")
    return f"mysql+pymysql://{user}:{pw}@{host}:{port}/{name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    SQLALCHEMY_DATABASE_URI = _db_uri(os.getenv("DB_NAME", "support_db"))
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}  # noqa: RUF012
    JWT_EXPIRES_MINUTES = int(os.getenv("JWT_EXPIRES_MINUTES", "480"))
    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini")
    AI_API_KEY = os.getenv("AI_API_KEY") or os.getenv("GEMINI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "gemini-3.5-flash-lite")
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")]  # noqa: RUF012
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_ENABLED = True
    MAX_CHAT_ROWS = 25

    # --- background work (embeddings, SLA sweeps). In-process thread; use a real queue in production.
    BACKGROUND_JOBS = os.getenv("BACKGROUND_JOBS", "true").lower() == "true"

    # --- predictive SLA monitoring (rule-based scoring engine, NOT machine learning)
    SLA_SWEEP_INTERVAL_SECONDS = int(os.getenv("SLA_SWEEP_INTERVAL_SECONDS", "300"))
    SLA_RISK_HIGH = int(os.getenv("SLA_RISK_HIGH", "70"))
    SLA_RISK_MEDIUM = int(os.getenv("SLA_RISK_MEDIUM", "40"))
    SLA_HISTORY_DAYS = int(os.getenv("SLA_HISTORY_DAYS", "90"))
    SLA_HISTORY_MIN_SAMPLES = int(os.getenv("SLA_HISTORY_MIN_SAMPLES", "5"))

    # --- duplicate / related complaint detection (embeddings + FAISS)
    EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "sentence-transformers")  # or "disabled"
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    # Defaults chosen with scripts/evaluate_similarity.py on tests/data/similarity_pairs.json (see docs).
    SIMILARITY_RELATED_THRESHOLD = float(os.getenv("SIMILARITY_RELATED_THRESHOLD", "0.55"))
    SIMILARITY_DUPLICATE_THRESHOLD = float(os.getenv("SIMILARITY_DUPLICATE_THRESHOLD", "0.75"))
    SIMILARITY_TOP_K = int(os.getenv("SIMILARITY_TOP_K", "20"))
    SIMILARITY_MAX_LINKS = int(os.getenv("SIMILARITY_MAX_LINKS", "10"))
    SIMILARITY_LOOKBACK_DAYS = int(os.getenv("SIMILARITY_LOOKBACK_DAYS", "30"))
    SIMILARITY_RELATED_WINDOW_DAYS = int(os.getenv("SIMILARITY_RELATED_WINDOW_DAYS", "14"))
    SIMILARITY_DUPLICATE_WINDOW_DAYS = int(os.getenv("SIMILARITY_DUPLICATE_WINDOW_DAYS", "30"))
    SIMILARITY_RECENT_CLOSED_DAYS = int(os.getenv("SIMILARITY_RECENT_CLOSED_DAYS", "7"))


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key-for-tests-only-0123456789"
    SQLALCHEMY_DATABASE_URI = _db_uri(os.getenv("TEST_DB_NAME", "support_db_test"))
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "isolation_level": "READ COMMITTED"}  # noqa: RUF012
    AI_PROVIDER = "fake"
    RATELIMIT_ENABLED = False
    BACKGROUND_JOBS = False  # run jobs inline so tests are deterministic


class PerfConfig(Config):
    """Dedicated database for the synthetic performance dataset (never the app or test database)."""

    TESTING = True
    SECRET_KEY = "perf-secret-key-for-benchmarks-only-0123456789"
    SQLALCHEMY_DATABASE_URI = _db_uri(os.getenv("PERF_DB_NAME", "support_db_perf"))
    AI_PROVIDER = "fake"
    RATELIMIT_ENABLED = False
    BACKGROUND_JOBS = False
    EMBEDDING_PROVIDER = "disabled"
