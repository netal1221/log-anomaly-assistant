from pathlib import Path
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE_PATH = DATA_DIR / "app.log"
SQLITE_DB_PATH = DATA_DIR / "incidents.db"
CHROMA_DIR = DATA_DIR / "chroma_db"

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


class DetectorSettings(BaseModel):
    bucket_seconds: int = 5
    window_size: int = 12
    z_threshold: float = 2.5
    min_errors_for_alert: int = 3
    cooldown_seconds: int = 20
