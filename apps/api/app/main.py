from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import (
    AUDIO_DIR,
    FRONTEND_ORIGINS,
    LMSTUDIO_MODEL,
    MAX_UPLOAD_MB,
    TRANSCRIPT_DIR,
    VIDEO_DIR,
    WHISPER_MODEL,
    ensure_storage_dirs,
)
from .database import SessionLocal, get_db, init_db
from .models import AIAnalysis, Clip, ClipNote, Quiz, Video
from .schemas import (
    AIResult,
    ClipAnalysisJobRead,
    ClipRead,
    ClipUpdate,
    HealthRead,
    VideoDetail,
    VideoRead,
    YouTubeRequest,
)
from .services.clips import build_candidate_clips_from_whisper_segments
from .services.lm_studio import (
    UNAVAILABLE_MESSAGE,
    analyze_clip_batch,
    analyze_transcript,
    generate_quiz,
    lm_studio_available,
)
from .services.system import (
    LocalToolError,
    ToolUnavailableError,
    extract_audio,
    probe_duration,
    tool_available,
    try_probe_duration,
)
from .services.transcription import transcribe_audio
from .services.youtube import download_video, fetch_metadata, is_youtube_url


ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
ANALYSIS_JOBS: dict[int, dict[str, Any]] = {}
ANALYSIS_JOBS_LOCK = Lock()
DOWNLOAD_JOBS: dict[int, dict[str, Any]] = {}
DOWNLOAD_JOBS_LOCK = Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_storage_dirs()
    init_db()
    with SessionLocal() as db:
        interrupted = db.scalars(select(Video).where(Video.status == "downloading")).all()
        for video in interrupted:
            video.status = "failed"
            video.error_message = "The YouTube download was interrupted. Delete it and import it again."
        if interrupted:
            db.commit()
    yield


ensure_storage_dirs()
app = FastAPI(title="Shadowing Clips API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/media/videos", StaticFiles(directory=str(VIDEO_DIR)), name="videos")


def clean_filename(filename: str) -> str:
    name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .")
    return cleaned[:240] or "video"


def get_video_or_404(db: Session, video_id: int) -> Video:
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


def get_clip_or_404(db: Session, clip_id: int) -> Clip:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    return clip


def video_artifact_paths(video: Video) -> list[Path]:
    paths = [
        AUDIO_DIR / f"{video.id}.wav",
        TRANSCRIPT_DIR / f"{video.id}.json",
    ]
    video_path = (VIDEO_DIR / video.filename).resolve()
    if video_path.parent == VIDEO_DIR.resolve():
        paths.append(video_path)
    return paths


def video_payload(video: Video, detail: bool = False) -> dict[str, Any]:
    with DOWNLOAD_JOBS_LOCK:
        download = DOWNLOAD_JOBS.get(video.id, {}).copy()
    data = {
        "id": video.id,
        "source_type": video.source_type,
        "source_url": video.source_url,
        "webpage_url": video.webpage_url,
        "title": video.title,
        "filename": video.filename,
        "original_filename": video.original_filename,
        "duration_seconds": video.duration_seconds,
        "status": video.status,
        "error_message": video.error_message,
        "download_progress": download.get("progress"),
        "downloaded_bytes": download.get("downloaded_bytes"),
        "download_total_bytes": download.get("total_bytes"),
        "download_speed": download.get("speed"),
        "download_eta": download.get("eta"),
        "created_at": video.created_at,
        "updated_at": video.updated_at,
        "media_url": f"/media/videos/{quote(video.filename)}",
    }
    if detail:
        data["transcript_text"] = video.transcript_text
    return data


def clip_payload(clip: Clip) -> dict[str, Any]:
    try:
        phrases = json.loads(clip.useful_phrases) if clip.useful_phrases else []
    except json.JSONDecodeError:
        phrases = []
    return {
        "id": clip.id,
        "video_id": clip.video_id,
        "start_time": clip.start_time,
        "end_time": clip.end_time,
        "duration": clip.duration,
        "transcript": clip.transcript,
        "importance_score": clip.importance_score,
        "shadowing_score": clip.shadowing_score,
        "vocabulary_score": clip.vocabulary_score,
        "technical_score": clip.technical_score,
        "completeness_score": clip.completeness_score,
        "difficulty": clip.difficulty,
        "category": clip.category,
        "useful_phrases": phrases,
        "is_recommended": clip.is_recommended,
        "is_useful": clip.is_useful,
        "personal_notes": clip.note.notes if clip.note else "",
        "created_at": clip.created_at,
    }


@app.get("/health", response_model=HealthRead)
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "ffmpeg_available": tool_available("ffmpeg"),
        "ffprobe_available": tool_available("ffprobe"),
        "ytdlp_available": tool_available("yt-dlp"),
        "lm_studio_available": lm_studio_available(),
        "whisper_model": WHISPER_MODEL,
    }


@app.post("/videos", response_model=VideoRead, status_code=201)
async def upload_video(file: UploadFile = File(...), db: Session = Depends(get_db)):
    original = clean_filename(file.filename or "video")
    extension = Path(original).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported format. Use .mp4, .mov, .mkv, or .webm.",
        )

    stored_name = f"{uuid4().hex}{extension}"
    destination = VIDEO_DIR / stored_name
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    total = 0

    try:
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is larger than the {MAX_UPLOAD_MB} MB local limit.",
                    )
                output.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    video = Video(
        source_type="upload",
        filename=stored_name,
        original_filename=original,
        title=Path(original).stem,
        duration_seconds=try_probe_duration(destination),
        status="uploaded",
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video_payload(video)


def update_download_job(video_id: int, **updates: Any) -> None:
    with DOWNLOAD_JOBS_LOCK:
        current = DOWNLOAD_JOBS.setdefault(video_id, {})
        current.update(updates)


def run_youtube_import(video_id: int, url: str, temporary_name: str) -> None:
    def report_progress(progress: dict[str, float | int | None]) -> None:
        downloaded = progress.get("downloaded_bytes")
        total = progress.get("total_bytes")
        percentage = None
        if isinstance(downloaded, (int, float)) and isinstance(total, (int, float)) and total > 0:
            percentage = min(99.9, downloaded / total * 100)

        with DOWNLOAD_JOBS_LOCK:
            current = DOWNLOAD_JOBS.setdefault(video_id, {})
            if percentage is not None:
                current["progress"] = max(float(current.get("progress") or 0), percentage)
            current.update(
                downloaded_bytes=downloaded,
                total_bytes=total,
                speed=progress.get("speed"),
                eta=progress.get("eta"),
            )

    with SessionLocal() as db:
        try:
            metadata = fetch_metadata(url)
            video = db.get(Video, video_id)
            if video is None:
                return
            video.title = str(metadata.get("title") or "YouTube video")[:500]
            video.original_filename = clean_filename(f"{video.title}.mp4")
            video.duration_seconds = float(metadata.get("duration") or 0)
            video.webpage_url = str(metadata.get("webpage_url") or url)
            db.commit()

            destination_base = VIDEO_DIR / Path(temporary_name).stem
            downloaded = download_video(url, destination_base, report_progress)
            db.refresh(video)
            video.filename = downloaded.name
            video.duration_seconds = float(
                metadata.get("duration") or try_probe_duration(downloaded)
            )
            video.status = "uploaded"
            video.error_message = None
            db.commit()
            update_download_job(video_id, progress=100.0, eta=0)
        except Exception as exc:
            db.rollback()
            destination_stem = Path(temporary_name).stem
            for artifact in VIDEO_DIR.glob(f"{destination_stem}.*"):
                artifact.unlink(missing_ok=True)
            video = db.get(Video, video_id)
            if video is not None:
                video.status = "failed"
                video.error_message = str(exc) or "The YouTube download failed."
                db.commit()


@app.post("/videos/youtube", response_model=VideoRead, status_code=202)
def import_youtube(
    payload: YouTubeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    url = str(payload.url)
    if not is_youtube_url(url):
        raise HTTPException(status_code=422, detail="Enter a valid YouTube URL.")

    temporary_name = f"{uuid4().hex}.mp4"
    video = Video(
        source_type="youtube",
        source_url=url,
        filename=temporary_name,
        original_filename=temporary_name,
        duration_seconds=0,
        status="downloading",
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    update_download_job(
        video.id,
        progress=0.0,
        downloaded_bytes=0,
        total_bytes=None,
        speed=None,
        eta=None,
    )
    background_tasks.add_task(run_youtube_import, video.id, url, temporary_name)
    return video_payload(video)


@app.get("/videos", response_model=list[VideoRead])
def list_videos(db: Session = Depends(get_db)):
    videos = db.scalars(select(Video).order_by(Video.created_at.desc())).all()
    return [video_payload(video) for video in videos]


@app.get("/videos/{video_id}", response_model=VideoDetail)
def get_video(video_id: int, db: Session = Depends(get_db)):
    return video_payload(get_video_or_404(db, video_id), detail=True)


@app.delete("/videos/{video_id}", status_code=204)
def delete_video(video_id: int, db: Session = Depends(get_db)) -> Response:
    video = get_video_or_404(db, video_id)
    if video.status == "downloading":
        raise HTTPException(status_code=409, detail="Wait for the YouTube download to finish.")
    try:
        for path in video_artifact_paths(video):
            path.unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="The video files could not be deleted from local storage.",
        ) from exc

    db.delete(video)
    db.commit()
    with DOWNLOAD_JOBS_LOCK:
        DOWNLOAD_JOBS.pop(video_id, None)
    return Response(status_code=204)


@app.post("/videos/{video_id}/process", response_model=VideoDetail)
def process_video(video_id: int, db: Session = Depends(get_db)):
    video = get_video_or_404(db, video_id)
    if video.status == "transcribed" or video.clips:
        raise HTTPException(
            status_code=409,
            detail="This video has already been processed. Clip regeneration is not available.",
        )
    video_path = (VIDEO_DIR / video.filename).resolve()
    if video_path.parent != VIDEO_DIR.resolve() or not video_path.is_file():
        raise HTTPException(status_code=404, detail="The local video file is missing.")

    video.status = "processing"
    video.error_message = None
    db.commit()

    audio_path = AUDIO_DIR / f"{video.id}.wav"
    try:
        extract_audio(video_path, audio_path)
        segments, metadata = transcribe_audio(audio_path)
        if not segments:
            raise RuntimeError("Whisper produced no English transcript segments.")

        candidate_clips = build_candidate_clips_from_whisper_segments(segments)
        if not candidate_clips:
            raise RuntimeError("Whisper produced no timestamped clip candidates.")

        transcript_document = {
            "video_id": video.id,
            "metadata": metadata,
            "segments": segments,
        }
        (TRANSCRIPT_DIR / f"{video.id}.json").write_text(
            json.dumps(transcript_document, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        for candidate in candidate_clips:
            video.clips.append(Clip(**candidate))

        video.transcript_text = " ".join(segment["text"] for segment in segments)
        video.duration_seconds = video.duration_seconds or probe_duration(video_path)
        video.status = "transcribed"
        video.error_message = None
        db.commit()
        db.refresh(video)
        return video_payload(video, detail=True)
    except Exception as exc:
        db.rollback()
        video = get_video_or_404(db, video_id)
        video.status = "failed"
        video.error_message = str(exc)
        db.commit()
        status_code = (
            503
            if isinstance(exc, (LocalToolError, ToolUnavailableError, RuntimeError))
            else 500
        )
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@app.get("/videos/{video_id}/clips", response_model=list[ClipRead])
def list_clips(video_id: int, db: Session = Depends(get_db)):
    get_video_or_404(db, video_id)
    clips = db.scalars(
        select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
    ).all()
    return [clip_payload(clip) for clip in clips]


@app.get("/clips/{clip_id}", response_model=ClipRead)
def get_clip(clip_id: int, db: Session = Depends(get_db)):
    return clip_payload(get_clip_or_404(db, clip_id))


@app.patch("/clips/{clip_id}", response_model=ClipRead)
def update_clip(clip_id: int, payload: ClipUpdate, db: Session = Depends(get_db)):
    clip = get_clip_or_404(db, clip_id)
    if payload.is_useful is not None:
        clip.is_useful = payload.is_useful
    if payload.personal_notes is not None:
        if clip.note is None:
            clip.note = ClipNote(notes=payload.personal_notes)
        else:
            clip.note.notes = payload.personal_notes
    db.commit()
    db.refresh(clip)
    return clip_payload(clip)


SCORE_FIELDS = (
    "importance_score",
    "shadowing_score",
    "vocabulary_score",
    "technical_score",
    "completeness_score",
)
CLIP_CATEGORIES = {"recommended", "shadowing", "vocabulary", "interview", "general"}
CLIP_ANALYSIS_BATCH_SIZE = 5


def apply_analysis_to_clip(clip: Clip, data: dict[str, Any]) -> None:
    for field in SCORE_FIELDS:
        score = data.get(field)
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            setattr(clip, field, max(1, min(10, float(score))))

    difficulty = data.get("difficulty")
    if difficulty in {"A2", "B1", "B2", "C1"}:
        clip.difficulty = difficulty
    category = data.get("category")
    if category in {"recommended", "general"}:
        shadowing = data.get("shadowing_score")
        vocabulary = data.get("vocabulary_score")
        if isinstance(shadowing, (int, float)) and isinstance(vocabulary, (int, float)):
            if shadowing >= 5 and shadowing > vocabulary:
                category = "shadowing"
            elif vocabulary >= 5 and vocabulary > shadowing:
                category = "vocabulary"
    if category in CLIP_CATEGORIES:
        clip.category = category
    phrases = data.get("useful_phrases")
    if isinstance(phrases, list):
        clip.useful_phrases = json.dumps(
            [phrase for phrase in phrases if isinstance(phrase, str)], ensure_ascii=False
        )


def run_analysis(clip: Clip, db: Session) -> AIResult:
    try:
        data = analyze_transcript(clip.transcript)
    except RuntimeError as exc:
        detail = str(exc) if str(exc) else UNAVAILABLE_MESSAGE
        raise HTTPException(status_code=503, detail=detail) from exc

    apply_analysis_to_clip(clip, data)
    db.add(AIAnalysis(clip_id=clip.id, model=LMSTUDIO_MODEL, response_json=json.dumps(data)))
    db.commit()
    return AIResult(data=data, model=LMSTUDIO_MODEL)


@app.post("/clips/{clip_id}/analyze", response_model=AIResult)
@app.post("/api/clips/{clip_id}/analyze", response_model=AIResult, include_in_schema=False)
def analyze_clip(clip_id: int, db: Session = Depends(get_db)):
    return run_analysis(get_clip_or_404(db, clip_id), db)


def recommendation_count(duration_seconds: float) -> int:
    if duration_seconds < 300:
        return round(5 + (3 * max(duration_seconds, 0) / 300))
    if duration_seconds <= 900:
        return round(10 + (5 * (duration_seconds - 300) / 600))
    return round(15 + (10 * min((duration_seconds - 900) / 900, 1)))


def recommendation_score(clip: Clip) -> float:
    return (
        (clip.importance_score or 0) * 0.35
        + (clip.shadowing_score or 0) * 0.25
        + (clip.vocabulary_score or 0) * 0.15
        + (clip.technical_score or 0) * 0.10
        + (clip.completeness_score or 0) * 0.15
    )


def clip_analysis_complete(clip: Clip) -> bool:
    return all(getattr(clip, field) is not None for field in SCORE_FIELDS)


def apply_video_recommendations(video: Video, clips: list[Clip]) -> int:
    analyzed = [clip for clip in clips if clip_analysis_complete(clip)]
    for clip in clips:
        clip.is_recommended = False
    recommendation_limit = min(recommendation_count(video.duration_seconds), len(analyzed))
    recommended = sorted(
        analyzed,
        key=lambda clip: (recommendation_score(clip), -clip.start_time),
        reverse=True,
    )[:recommendation_limit]
    for clip in recommended:
        clip.is_recommended = True
    return len(recommended)


def update_analysis_job(video_id: int, **updates: Any) -> None:
    with ANALYSIS_JOBS_LOCK:
        current = ANALYSIS_JOBS.setdefault(video_id, {"video_id": video_id})
        current.update(updates)


def analysis_job_payload(
    video_id: int, clips: list[Clip], status: str | None = None
) -> dict[str, Any]:
    analyzed = sum(clip_analysis_complete(clip) for clip in clips)
    recommended = sum(clip.is_recommended for clip in clips)
    with ANALYSIS_JOBS_LOCK:
        current = ANALYSIS_JOBS.get(video_id, {}).copy()
    return {
        "video_id": video_id,
        "status": status or current.get("status") or ("complete" if analyzed == len(clips) else "idle"),
        "total_clips": len(clips),
        "analyzed_clips": analyzed,
        "recommended_clips": recommended,
        "error_message": current.get("error_message"),
    }


def run_video_clip_analysis(video_id: int) -> None:
    update_analysis_job(video_id, status="running", error_message=None)
    try:
        with SessionLocal() as db:
            video = db.get(Video, video_id)
            if video is None:
                raise RuntimeError("Video not found")
            clips = db.scalars(
                select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
            ).all()
            pending = [clip for clip in clips if not clip_analysis_complete(clip)]

            for offset in range(0, len(pending), CLIP_ANALYSIS_BATCH_SIZE):
                batch = pending[offset : offset + CLIP_ANALYSIS_BATCH_SIZE]
                batch_data = analyze_clip_batch(
                    [
                        {
                            "clip_id": clip.id,
                            "start_time": clip.start_time,
                            "end_time": clip.end_time,
                            "transcript": clip.transcript,
                        }
                        for clip in batch
                    ]
                )
                clips_by_id = {clip.id: clip for clip in batch}
                for data in batch_data:
                    clip = clips_by_id[data["clip_id"]]
                    apply_analysis_to_clip(clip, data)
                    db.add(
                        AIAnalysis(
                            clip_id=clip.id,
                            model=LMSTUDIO_MODEL,
                            response_json=json.dumps(data, ensure_ascii=False),
                        )
                    )

                recommended_count = apply_video_recommendations(video, clips)
                db.commit()
                update_analysis_job(
                    video_id,
                    analyzed_clips=sum(clip_analysis_complete(clip) for clip in clips),
                    recommended_clips=recommended_count,
                )

            recommended_count = apply_video_recommendations(video, clips)
            db.commit()
            update_analysis_job(
                video_id,
                status="complete",
                total_clips=len(clips),
                analyzed_clips=sum(clip_analysis_complete(clip) for clip in clips),
                recommended_clips=recommended_count,
                error_message=None,
            )
    except Exception as exc:
        update_analysis_job(video_id, status="failed", error_message=str(exc) or UNAVAILABLE_MESSAGE)


@app.post(
    "/videos/{video_id}/analyze-clips",
    response_model=ClipAnalysisJobRead,
    status_code=202,
)
def analyze_video_clips(
    video_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    video = get_video_or_404(db, video_id)
    clips = db.scalars(
        select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
    ).all()
    if not clips:
        raise HTTPException(status_code=409, detail="Process the video before analyzing clips.")

    with ANALYSIS_JOBS_LOCK:
        existing = ANALYSIS_JOBS.get(video_id, {}).copy()
    if existing.get("status") in {"queued", "running"}:
        return analysis_job_payload(video_id, clips, status=existing["status"])

    if all(clip_analysis_complete(clip) for clip in clips):
        apply_video_recommendations(video, clips)
        db.commit()
        update_analysis_job(video_id, status="complete", error_message=None)
        return analysis_job_payload(video_id, clips, status="complete")

    if not lm_studio_available():
        raise HTTPException(status_code=503, detail=UNAVAILABLE_MESSAGE)

    update_analysis_job(
        video_id,
        status="queued",
        total_clips=len(clips),
        analyzed_clips=sum(clip_analysis_complete(clip) for clip in clips),
        recommended_clips=sum(clip.is_recommended for clip in clips),
        error_message=None,
    )
    background_tasks.add_task(run_video_clip_analysis, video_id)
    return analysis_job_payload(video_id, clips, status="queued")


@app.get(
    "/videos/{video_id}/analysis-status",
    response_model=ClipAnalysisJobRead,
)
def get_video_analysis_status(video_id: int, db: Session = Depends(get_db)):
    get_video_or_404(db, video_id)
    clips = db.scalars(
        select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
    ).all()
    return analysis_job_payload(video_id, clips)


def run_quiz(clip: Clip, db: Session) -> AIResult:
    try:
        data = generate_quiz(clip.transcript)
    except RuntimeError as exc:
        detail = str(exc) if str(exc) else UNAVAILABLE_MESSAGE
        raise HTTPException(status_code=503, detail=detail) from exc
    db.add(Quiz(clip_id=clip.id, model=LMSTUDIO_MODEL, response_json=json.dumps(data)))
    db.commit()
    return AIResult(data=data, model=LMSTUDIO_MODEL)


@app.post("/clips/{clip_id}/quiz", response_model=AIResult)
@app.post("/api/clips/{clip_id}/quiz", response_model=AIResult, include_in_schema=False)
def quiz_clip(clip_id: int, db: Session = Depends(get_db)):
    return run_quiz(get_clip_or_404(db, clip_id), db)
