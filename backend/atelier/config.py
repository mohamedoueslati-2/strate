import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATA = Path(os.getenv("STRATE_DATA_DIR", ROOT / "data")).resolve()
API_URL = os.getenv("STRATE_API_URL", "http://127.0.0.1:8010").rstrip("/")
API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODE = os.getenv("STRATE_MODE", "auto").lower()
if MODE not in {"auto", "gemini", "local"}:
    raise ValueError("STRATE_MODE doit être auto, gemini ou local.")
if MODE == "gemini" and not API_KEY:
    raise ValueError("Renseignez GEMINI_API_KEY dans le fichier .env du projet.")
GEMINI = bool(API_KEY) and MODE != "local"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GENERATION_RPM = int(os.getenv("GEMINI_REQUESTS_PER_MINUTE", "15"))
if GENERATION_RPM < 1:
    raise ValueError("GEMINI_REQUESTS_PER_MINUTE doit être un entier positif.")
EMBEDDING_MODEL = "gemini-embedding-2"
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
MAX_BYTES = 256 * 1024 * 1024
FORMATS = {
    ".pdf": "pdf",
    ".docx": "word",
    ".pptx": "slides",
    ".mp4": "video",
    ".mov": "video",
    ".mkv": "video",
    ".webm": "video",
    ".m4v": "video",
}


def directory(source_id: str) -> Path:
    return DATA / "sources" / source_id
