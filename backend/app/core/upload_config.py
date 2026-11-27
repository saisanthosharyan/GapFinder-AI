from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BACKEND_DIR / "uploads"

MAX_UPLOAD_SIZE = 15 * 1024 * 1024

ALLOWED_EXTENSIONS = {".pdf"}
ALLOWED_CONTENT_TYPES = {"application/pdf"}

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
