from __future__ import annotations

import re
from typing import Any


STRONG_END_RE = re.compile(r"[.!?][\"')\]]*$")


def _fallback_atoms(segment: dict[str, Any], max_duration: float) -> list[dict[str, Any]]:
    start = float(segment["start"])
    end = float(segment["end"])
    text = str(segment.get("text") or "").strip()
    if not text or end <= start:
        return []

    tokens = text.split()
    if end - start <= max_duration or len(tokens) < 2:
        return [{"start": start, "end": end, "text": text}]

    # Word timestamps are normally present. Interpolation keeps coverage usable
    # when a custom Whisper configuration omits them.
    step = (end - start) / len(tokens)
    return [
        {
            "start": start + (index * step),
            "end": start + ((index + 1) * step),
            "text": token,
        }
        for index, token in enumerate(tokens)
    ]


def _whisper_atoms(
    segments: list[dict[str, Any]], max_duration: float
) -> list[dict[str, Any]]:
    atoms: list[dict[str, Any]] = []
    for segment in segments:
        words = segment.get("words")
        valid_words: list[dict[str, Any]] = []
        if isinstance(words, list):
            for word in words:
                if not isinstance(word, dict) or not str(word.get("word") or "").strip():
                    continue
                try:
                    start = float(word["start"])
                    end = float(word["end"])
                except (KeyError, TypeError, ValueError):
                    continue
                if end > start:
                    valid_words.append(
                        {"start": start, "end": end, "text": str(word["word"]).strip()}
                    )

        atoms.extend(valid_words or _fallback_atoms(segment, max_duration))

    return sorted(atoms, key=lambda atom: (atom["start"], atom["end"]))


def _candidate_from_atoms(atoms: list[dict[str, Any]]) -> dict[str, Any]:
    start = float(atoms[0]["start"])
    end = float(atoms[-1]["end"])
    transcript = " ".join(str(atom["text"]).strip() for atom in atoms).strip()
    transcript = re.sub(r"\s+([,.!?;:])", r"\1", transcript)
    return {
        "start_time": round(start, 3),
        "end_time": round(end, 3),
        "duration": round(end - start, 3),
        "transcript": transcript,
        "category": "general",
        "is_recommended": False,
    }


def build_candidate_clips_from_whisper_segments(
    segments: list[dict[str, Any]],
    min_duration: float = 8.0,
    target_duration: float = 12.0,
    max_duration: float = 16.0,
) -> list[dict[str, Any]]:
    """Build chronological practice clips while preserving all transcribed speech."""
    if not 0 < min_duration <= target_duration <= max_duration:
        raise ValueError("Clip durations must satisfy 0 < min <= target <= max.")

    atoms = _whisper_atoms(segments, max_duration)
    clips: list[dict[str, Any]] = []
    index = 0

    while index < len(atoms):
        start_time = float(atoms[index]["start"])
        possible_ends: list[int] = []
        for end_index in range(index, len(atoms)):
            duration = float(atoms[end_index]["end"]) - start_time
            if duration <= max_duration:
                possible_ends.append(end_index)
            else:
                break

        if not possible_ends:
            possible_ends = [index]

        eligible = [
            end_index
            for end_index in possible_ends
            if float(atoms[end_index]["end"]) - start_time >= min_duration
        ]
        strong_ends = [
            end_index
            for end_index in eligible
            if STRONG_END_RE.search(str(atoms[end_index]["text"]).strip())
        ]
        choices = strong_ends or eligible or possible_ends
        chosen_end = min(
            choices,
            key=lambda end_index: abs(
                (float(atoms[end_index]["end"]) - start_time) - target_duration
            ),
        )

        clips.append(_candidate_from_atoms(atoms[index : chosen_end + 1]))
        index = chosen_end + 1

    if len(clips) > 1 and clips[-1]["duration"] < min_duration:
        merged_duration = clips[-1]["end_time"] - clips[-2]["start_time"]
        if merged_duration <= max_duration:
            tail = clips.pop()
            previous = clips[-1]
            previous["end_time"] = tail["end_time"]
            previous["duration"] = round(merged_duration, 3)
            previous["transcript"] = f'{previous["transcript"]} {tail["transcript"]}'.strip()

    return clips
