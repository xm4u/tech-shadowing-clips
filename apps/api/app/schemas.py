from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class VideoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_type: str
    source_url: Optional[str]
    webpage_url: Optional[str]
    title: Optional[str]
    filename: str
    original_filename: str
    duration_seconds: float
    status: str
    error_message: Optional[str]
    download_progress: Optional[float] = None
    downloaded_bytes: Optional[int] = None
    download_total_bytes: Optional[int] = None
    download_speed: Optional[float] = None
    download_eta: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    media_url: str


class VideoDetail(VideoRead):
    transcript_text: Optional[str] = None


class YouTubeRequest(BaseModel):
    url: HttpUrl


class ClipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    video_id: int
    start_time: float
    end_time: float
    duration: float
    transcript: str
    importance_score: Optional[float]
    shadowing_score: Optional[float]
    vocabulary_score: Optional[float]
    technical_score: Optional[float]
    completeness_score: Optional[float]
    difficulty: Optional[str]
    category: Optional[str]
    useful_phrases: list[str] = Field(default_factory=list)
    is_recommended: bool
    is_useful: bool
    personal_notes: str = ""
    created_at: datetime


class ClipUpdate(BaseModel):
    is_useful: Optional[bool] = None
    personal_notes: Optional[str] = Field(default=None, max_length=10_000)


class HealthRead(BaseModel):
    status: str
    ffmpeg_available: bool
    ffprobe_available: bool
    ytdlp_available: bool
    lm_studio_available: bool
    whisper_model: str


class AIResult(BaseModel):
    data: dict[str, Any]
    model: str


class ClipAnalysisJobRead(BaseModel):
    video_id: int
    status: str
    total_clips: int
    analyzed_clips: int
    recommended_clips: int
    error_message: Optional[str] = None
