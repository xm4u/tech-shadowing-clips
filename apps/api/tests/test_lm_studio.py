import pytest

from app.services import lm_studio


def analysis(clip_id: int) -> dict:
    return {
        "clip_id": clip_id,
        "importance_score": 8,
        "shadowing_score": 7,
        "vocabulary_score": 6,
        "technical_score": 5,
        "completeness_score": 9,
        "difficulty": "B2",
        "category": "shadowing",
        "useful_phrases": ["useful phrase"],
        "phrasal_verbs": [],
        "technical_terms": [],
        "why_useful": "Clear and complete.",
    }


def test_analyze_clip_batch_sends_every_existing_clip(monkeypatch):
    clips = [
        {"clip_id": 10, "transcript": "First clip."},
        {"clip_id": 11, "transcript": "Second clip."},
    ]
    captured = {}

    def fake_chat_json(system_prompt, user_prompt, **kwargs):
        captured["system_prompt"] = system_prompt
        captured["user_prompt"] = user_prompt
        captured.update(kwargs)
        return {"clips": [analysis(10), analysis(11)]}

    monkeypatch.setattr(lm_studio, "chat_json", fake_chat_json)

    result = lm_studio.analyze_clip_batch(clips)

    assert [item["clip_id"] for item in result] == [10, 11]
    assert '"clip_id": 10' in captured["user_prompt"]
    assert '"clip_id": 11' in captured["user_prompt"]
    assert captured["schema"] == lm_studio.BATCH_ANALYSIS_SCHEMA
    assert "without removing" in captured["system_prompt"]


@pytest.mark.parametrize(
    "results",
    [
        [analysis(10)],
        [analysis(10), analysis(10)],
        [analysis(10), {**analysis(11), "clip_id": "11"}],
    ],
)
def test_analyze_clip_batch_requires_one_result_per_clip_id(monkeypatch, results):
    clips = [
        {"clip_id": 10, "transcript": "First clip."},
        {"clip_id": 11, "transcript": "Second clip."},
    ]
    monkeypatch.setattr(
        lm_studio, "chat_json", lambda *args, **kwargs: {"clips": results}
    )

    with pytest.raises(RuntimeError, match="exactly one result"):
        lm_studio.analyze_clip_batch(clips)


def test_analyze_clip_batch_rejects_missing_scores(monkeypatch):
    invalid = analysis(10)
    invalid.pop("completeness_score")
    monkeypatch.setattr(
        lm_studio,
        "chat_json",
        lambda *args, **kwargs: {"clips": [invalid]},
    )

    with pytest.raises(RuntimeError, match="invalid clip analysis fields"):
        lm_studio.analyze_clip_batch([{"clip_id": 10, "transcript": "Clip."}])
