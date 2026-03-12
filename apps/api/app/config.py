from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")
storage_setting = Path(os.getenv("STORAGE_DIR", "storage")).expanduser()
STORAGE_DIR = (
    storage_setting.resolve()
    if storage_setting.is_absolute()
    else (ROOT_DIR / storage_setting).resolve()
)
VIDEO_DIR = STORAGE_DIR / "videos"
AUDIO_DIR = STORAGE_DIR / "audio"
TRANSCRIPT_DIR = STORAGE_DIR / "transcripts"
EXPORT_DIR = STORAGE_DIR / "exports"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{STORAGE_DIR / 'tech-shadowing.db'}"

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
LMSTUDIO_BASE_URL = os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
LMSTUDIO_MODEL = os.getenv("LMSTUDIO_MODEL", "google/gemma-4-e4b")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "2048"))
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]


def ensure_storage_dirs() -> None:
    for directory in (STORAGE_DIR, VIDEO_DIR, AUDIO_DIR, TRANSCRIPT_DIR, EXPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)
