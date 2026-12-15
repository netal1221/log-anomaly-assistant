"""Application configuration, filesystem paths, and detector defaults."""

import os
import tempfile
from pathlib import Path
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))

# Vercel serverless bundles are read-only outside /tmp; local runs keep backend/data.
DATA_DIR = (
    Path(tempfile.gettempdir()) / "logpulse_data"
    if IS_VERCEL
    else BASE_DIR / "data"
)
DATA_DIR.mkdir(parents=True, exist_ok=True)

if IS_VERCEL:
    os.environ.setdefault("HF_HOME", str(DATA_DIR / "hf_cache"))
    os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(DATA_DIR / "st_cache"))

LOG_FILE_PATH = DATA_DIR / "app.log"
SQLITE_DB_PATH = DATA_DIR / "incidents.db"
CHROMA_DIR = DATA_DIR / "chroma_db"
RUNBOOKS_FILE_PATH = DATA_DIR / "runbooks.json"

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
ENABLE_HEAVY_ML = (
    not IS_VERCEL and os.getenv("ENABLE_HEAVY_ML", "false").lower() == "true"
)

TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()


class DetectorSettings(BaseModel):
    """Tunable parameters for sliding-window Z-Score detection and incident grouping."""

    bucket_seconds: int = Field(default=5, ge=2, le=60)
    window_size: int = Field(default=12, ge=4, le=60)
    z_threshold: float = Field(default=2.5, ge=1.0, le=8.0)
    min_errors_for_alert: int = Field(default=3, ge=1, le=50)
    cooldown_seconds: int = Field(default=20, ge=5, le=300)
