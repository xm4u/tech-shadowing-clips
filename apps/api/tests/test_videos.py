import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models import AIAnalysis, Clip, ClipNote, Quiz, Video


@pytest.fixture
def api_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    original_session_local = main.SessionLocal
    main.SessionLocal = testing_session

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    main.ANALYSIS_JOBS.clear()
    main.DOWNLOAD_JOBS.clear()
    try:
        yield TestClient(main.app), testing_session
    finally:
        main.ANALYSIS_JOBS.clear()
        main.DOWNLOAD_JOBS.clear()
        main.app.dependency_overrides.clear()
        main.SessionLocal = original_session_local
        Base.metadata.drop_all(engine)
        engine.dispose()


def make_processed_video() -> Video:
    clip = Clip(
        start_time=1,
        end_time=12,
        duration=11,
        transcript="A complete practice clip.",
        note=ClipNote(notes="Remember this phrase."),
        analyses=[AIAnalysis(model="test", response_json="{}")],
        quizzes=[Quiz(model="test", response_json="{}")],
    )
    return Video(
        source_type="upload",
        filename="video.mp4",
        original_filename="video.mp4",
        duration_seconds=12,
        status="transcribed",
        transcript_text=clip.transcript,
        clips=[clip],
    )


def make_analysis(clip_id: int, score: float, category: str = "general") -> dict:
    return {
        "clip_id": clip_id,
        "importance_score": score,
        "shadowing_score": score,
        "vocabulary_score": score,
        "technical_score": score,
        "completeness_score": score,
        "difficulty": "B2",
        "category": category,
        "useful_phrases": ["practice phrase"],
        "phrasal_verbs": [],
        "technical_terms": [],
        "why_useful": "Useful for practice.",
    }


def test_youtube_import_runs_in_background_and_reports_progress(
    api_client, monkeypatch, tmp_path
):
    client, testing_session = api_client
    video_dir = tmp_path / "videos"
    video_dir.mkdir()
    monkeypatch.setattr(main, "VIDEO_DIR", video_dir)
    monkeypatch.setattr(
        main,
        "fetch_metadata",
        lambda _: {
            "title": "Async import",
            "duration": 60,
            "webpage_url": "https://www.youtube.com/watch?v=abc",
        },
    )

    def fake_download(url, destination_base, progress_callback):
        progress_callback(
            {
                "downloaded_bytes": 25,
                "total_bytes": 100,
                "speed": 10.0,
                "eta": 7.5,
            }
        )
        destination = destination_base.with_suffix(".mp4")
        destination.write_bytes(b"video")
        return destination

    monkeypatch.setattr(main, "download_video", fake_download)

    response = client.post(
        "/videos/youtube",
        json={"url": "https://www.youtube.com/watch?v=abc"},
    )

    assert response.status_code == 202
    assert response.json()["status"] == "downloading"
    assert response.json()["download_progress"] == 0
    video_id = response.json()["id"]
    current = client.get(f"/videos/{video_id}").json()
    assert current["status"] == "uploaded"
    assert current["download_progress"] == 100
    with testing_session() as db:
        assert db.get(Video, video_id).title == "Async import"


def test_cannot_delete_video_while_youtube_download_is_running(api_client):
    client, testing_session = api_client
    with testing_session() as db:
        video = Video(
            source_type="youtube",
            filename="pending.mp4",
            original_filename="pending.mp4",
            duration_seconds=0,
            status="downloading",
        )
        db.add(video)
        db.commit()
        video_id = video.id

    response = client.delete(f"/videos/{video_id}")

    assert response.status_code == 409
    assert response.json()["detail"] == "Wait for the YouTube download to finish."
def test_processed_video_cannot_be_processed_again(api_client):
    client, testing_session = api_client
    with testing_session() as db:
        video = make_processed_video()
        db.add(video)
        db.commit()
        video_id = video.id

    response = client.post(f"/videos/{video_id}/process")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "This video has already been processed. Clip regeneration is not available."
    )
    with testing_session() as db:
        assert db.scalar(select(func.count(Clip.id))) == 1


def test_process_builds_candidates_without_lm_studio(api_client, monkeypatch, tmp_path):
    client, testing_session = api_client
    video_dir = tmp_path / "videos"
    audio_dir = tmp_path / "audio"
    transcript_dir = tmp_path / "transcripts"
    for directory in (video_dir, audio_dir, transcript_dir):
        directory.mkdir()

    monkeypatch.setattr(main, "VIDEO_DIR", video_dir)
    monkeypatch.setattr(main, "AUDIO_DIR", audio_dir)
    monkeypatch.setattr(main, "TRANSCRIPT_DIR", transcript_dir)
    monkeypatch.setattr(main, "extract_audio", lambda *args: None)

    words = [
        {
            "start": float(index),
            "end": float(index + 1),
            "word": f" word{index}{'.' if (index + 1) % 12 == 0 else ''}",
        }
        for index in range(600)
    ]
    segments = [{"start": 0.0, "end": 600.0, "text": "Full transcript.", "words": words}]
    monkeypatch.setattr(
        main,
        "transcribe_audio",
        lambda _: (segments, {"duration": 600, "language": "en"}),
    )
    monkeypatch.setattr(
        main,
        "analyze_clip_batch",
        lambda _: (_ for _ in ()).throw(AssertionError("LM Studio must not be called")),
    )

    (video_dir / "video.mp4").write_bytes(b"video")
    with testing_session() as db:
        video = Video(
            source_type="upload",
            filename="video.mp4",
            original_filename="video.mp4",
            duration_seconds=600,
            status="uploaded",
        )
        db.add(video)
        db.commit()
        video_id = video.id

    response = client.post(f"/videos/{video_id}/process")

    assert response.status_code == 200
    with testing_session() as db:
        clips = db.scalars(
            select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
        ).all()
        assert len(clips) == 50
        assert clips[0].start_time == 0
        assert clips[-1].end_time == 600
        assert all(not clip.is_recommended for clip in clips)


def test_analyze_clips_scores_all_candidates_and_keeps_non_recommended(
    api_client, monkeypatch
):
    client, testing_session = api_client
    with testing_session() as db:
        video = Video(
            source_type="upload",
            filename="video.mp4",
            original_filename="video.mp4",
            duration_seconds=600,
            status="transcribed",
            clips=[
                Clip(
                    start_time=index * 12,
                    end_time=(index + 1) * 12,
                    duration=12,
                    transcript=f"Candidate {index}.",
                )
                for index in range(20)
            ],
        )
        db.add(video)
        db.commit()
        video_id = video.id

    batch_sizes = []

    def fake_analyze(batch):
        batch_sizes.append(len(batch))
        return [
            make_analysis(
                item["clip_id"],
                10 - (index % 10),
                ["shadowing", "vocabulary", "interview", "general"][index % 4],
            )
            for index, item in enumerate(batch)
        ]

    monkeypatch.setattr(main, "analyze_clip_batch", fake_analyze)
    monkeypatch.setattr(main, "lm_studio_available", lambda: True)

    response = client.post(f"/videos/{video_id}/analyze-clips")

    assert response.status_code == 202
    assert batch_sizes == [5, 5, 5, 5]
    status = client.get(f"/videos/{video_id}/analysis-status")
    assert status.json()["status"] == "complete"
    assert status.json()["analyzed_clips"] == 20
    with testing_session() as db:
        clips = db.scalars(select(Clip).where(Clip.video_id == video_id)).all()
        assert len(clips) == 20
        assert sum(clip.is_recommended for clip in clips) == 12
        assert all(clip.importance_score is not None for clip in clips)
        assert any(not clip.is_recommended for clip in clips)


def test_analyze_clips_failure_preserves_existing_candidates(api_client, monkeypatch):
    client, testing_session = api_client
    with testing_session() as db:
        video = make_processed_video()
        db.add(video)
        db.commit()
        video_id = video.id

    monkeypatch.setattr(
        main,
        "analyze_clip_batch",
        lambda _: (_ for _ in ()).throw(RuntimeError("LM Studio is off")),
    )
    monkeypatch.setattr(main, "lm_studio_available", lambda: True)

    response = client.post(f"/videos/{video_id}/analyze-clips")

    assert response.status_code == 202
    status = client.get(f"/videos/{video_id}/analysis-status")
    assert status.json()["status"] == "failed"
    assert status.json()["error_message"] == "LM Studio is off"
    with testing_session() as db:
        clips = db.scalars(select(Clip).where(Clip.video_id == video_id)).all()
        assert len(clips) == 1
        assert clips[0].importance_score is None
        assert clips[0].is_recommended is False


def test_analyze_clips_commits_completed_batches_and_can_resume(api_client, monkeypatch):
    client, testing_session = api_client
    with testing_session() as db:
        video = Video(
            source_type="upload",
            filename="partial.mp4",
            original_filename="partial.mp4",
            duration_seconds=600,
            status="transcribed",
            clips=[
                Clip(
                    start_time=index * 12,
                    end_time=(index + 1) * 12,
                    duration=12,
                    transcript=f"Candidate {index}.",
                )
                for index in range(10)
            ],
        )
        db.add(video)
        db.commit()
        video_id = video.id

    calls = 0

    def fail_second_batch(batch):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("Second batch failed")
        return [make_analysis(item["clip_id"], 8, "shadowing") for item in batch]

    monkeypatch.setattr(main, "analyze_clip_batch", fail_second_batch)
    monkeypatch.setattr(main, "lm_studio_available", lambda: True)

    response = client.post(f"/videos/{video_id}/analyze-clips")

    assert response.status_code == 202
    status = client.get(f"/videos/{video_id}/analysis-status").json()
    assert status["status"] == "failed"
    assert status["analyzed_clips"] == 5
    with testing_session() as db:
        clips = db.scalars(
            select(Clip).where(Clip.video_id == video_id).order_by(Clip.start_time)
        ).all()
        assert sum(clip.importance_score is not None for clip in clips) == 5
        assert sum(clip.is_recommended for clip in clips) == 5

    monkeypatch.setattr(
        main,
        "analyze_clip_batch",
        lambda batch: [make_analysis(item["clip_id"], 7, "vocabulary") for item in batch],
    )
    response = client.post(f"/videos/{video_id}/analyze-clips")

    assert response.status_code == 202
    status = client.get(f"/videos/{video_id}/analysis-status").json()
    assert status["status"] == "complete"
    assert status["analyzed_clips"] == 10


def test_delete_video_removes_database_records_and_local_artifacts(
    api_client, monkeypatch, tmp_path
):
    client, testing_session = api_client
    video_dir = tmp_path / "videos"
    audio_dir = tmp_path / "audio"
    transcript_dir = tmp_path / "transcripts"
    for directory in (video_dir, audio_dir, transcript_dir):
        directory.mkdir()

    monkeypatch.setattr(main, "VIDEO_DIR", video_dir)
    monkeypatch.setattr(main, "AUDIO_DIR", audio_dir)
    monkeypatch.setattr(main, "TRANSCRIPT_DIR", transcript_dir)

    with testing_session() as db:
        video = make_processed_video()
        db.add(video)
        db.commit()
        video_id = video.id

    artifacts = [
        video_dir / "video.mp4",
        audio_dir / f"{video_id}.wav",
        transcript_dir / f"{video_id}.json",
    ]
    for artifact in artifacts:
        artifact.write_text("test")

    response = client.delete(f"/videos/{video_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert all(not artifact.exists() for artifact in artifacts)
    with testing_session() as db:
        assert db.get(Video, video_id) is None
        assert db.scalar(select(func.count(Clip.id))) == 0
        assert db.scalar(select(func.count(ClipNote.id))) == 0
        assert db.scalar(select(func.count(AIAnalysis.id))) == 0
        assert db.scalar(select(func.count(Quiz.id))) == 0
