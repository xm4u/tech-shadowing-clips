from __future__ import annotations

from pathlib import Path

from ..config import WHISPER_COMPUTE_TYPE, WHISPER_DEVICE, WHISPER_MODEL


def transcribe_audio(audio_path: Path) -> tuple[list[dict], dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Install backend requirements first."
        ) from exc

    model = WhisperModel(
        WHISPER_MODEL,
        device=WHISPER_DEVICE,
        compute_type=WHISPER_COMPUTE_TYPE,
    )
    segment_generator, info = model.transcribe(
        str(audio_path),
        language="en",
        beam_size=5,
        vad_filter=True,
        word_timestamps=True,
    )
    segments = []
    for segment in segment_generator:
        if not segment.text.strip():
            continue
        words = [
            {
                "start": round(float(word.start), 3),
                "end": round(float(word.end), 3),
                "word": word.word,
            }
            for word in (segment.words or [])
            if word.start is not None and word.end is not None
        ]
        segments.append(
            {
                "start": round(float(segment.start), 3),
                "end": round(float(segment.end), 3),
                "text": segment.text.strip(),
                "words": words,
            }
        )
    metadata = {
        "language": info.language,
        "language_probability": float(info.language_probability),
        "duration": float(info.duration),
        "model": WHISPER_MODEL,
    }
    return segments, metadata
