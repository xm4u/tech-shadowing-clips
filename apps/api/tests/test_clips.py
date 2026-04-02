from app.services.clips import build_candidate_clips_from_whisper_segments


def make_words(duration: int, sentence_length: int = 12):
    words = []
    for index in range(duration):
        text = f"word{index}"
        if (index + 1) % sentence_length == 0:
            text += "."
        words.append(
            {
                "start": float(index),
                "end": float(index + 1),
                "word": f" {text}",
            }
        )
    return words


def test_builds_full_coverage_for_ten_minutes_of_continuous_speech():
    segments = [
        {
            "start": 0.0,
            "end": 600.0,
            "text": "Continuous speech",
            "words": make_words(600),
        }
    ]

    clips = build_candidate_clips_from_whisper_segments(segments)

    assert len(clips) == 50
    assert clips[0]["start_time"] == 0.0
    assert clips[-1]["end_time"] == 600.0
    assert all(8 <= clip["duration"] <= 16 for clip in clips)
    assert sum(len(clip["transcript"].split()) for clip in clips) == 600
    assert all(clip["category"] == "general" for clip in clips)
    assert all(clip["is_recommended"] is False for clip in clips)


def test_prefers_strong_punctuation_over_a_closer_non_sentence_boundary():
    words = make_words(24, sentence_length=10)

    clips = build_candidate_clips_from_whisper_segments(
        [{"start": 0.0, "end": 24.0, "text": "Speech", "words": words}]
    )

    assert clips[0]["end_time"] == 10.0
    assert clips[0]["transcript"].endswith(".")
    assert clips[1]["start_time"] == 10.0


def test_falls_back_to_segment_timestamps_without_dropping_content():
    segments = [
        {"start": 0.0, "end": 6.0, "text": "First fragment"},
        {"start": 6.0, "end": 12.0, "text": "continues here."},
        {"start": 12.0, "end": 18.0, "text": "Final thought."},
    ]

    clips = build_candidate_clips_from_whisper_segments(segments)

    assert clips[0]["start_time"] == 0.0
    assert clips[-1]["end_time"] == 18.0
    assert "First fragment" in " ".join(clip["transcript"] for clip in clips)
    assert "Final thought." in " ".join(clip["transcript"] for clip in clips)


def test_rejects_invalid_duration_configuration():
    try:
        build_candidate_clips_from_whisper_segments([], min_duration=16, max_duration=8)
    except ValueError as exc:
        assert "min <= target <= max" in str(exc)
    else:
        raise AssertionError("Expected invalid clip durations to be rejected")
