from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..config import LMSTUDIO_BASE_URL, LMSTUDIO_MODEL


UNAVAILABLE_MESSAGE = "LM Studio is not running or the local model is unavailable."
SCORE_FIELDS = (
    "importance_score",
    "shadowing_score",
    "vocabulary_score",
    "technical_score",
    "completeness_score",
)
CATEGORIES = {"recommended", "shadowing", "vocabulary", "interview", "general"}
COACH_PROMPT = (
    "You are an English listening and shadowing coach for software developers. "
    "Analyze this short tech transcript. Return only valid JSON. Focus on useful "
    "phrases, phrasal verbs, technical vocabulary, and whether this clip is good "
    "for shadowing practice."
)
CLIP_BATCH_PROMPT = (
    "You are an English listening and shadowing coach for software developers. "
    "Analyze every supplied clip without removing, combining, or inventing clips. "
    "Return one result for each provided clip_id. Score practice value honestly, including "
    "low scores when appropriate, and return only valid JSON. Use the full 1-10 scale: "
    "1-2 means unsuitable, 3-4 weak, 5-6 usable, 7-8 strong, and 9-10 exceptional. "
    "Category is the clip's primary use: shadowing for rhythm and repeatability, vocabulary "
    "for reusable language or terminology, interview for hiring/career Q&A, and general only "
    "when none clearly applies. The backend chooses recommendations, so do not use the "
    "recommended category. Keep explanations and metadata concise."
)
ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "importance_score": {"type": "number", "minimum": 1, "maximum": 10},
        "shadowing_score": {"type": "number", "minimum": 1, "maximum": 10},
        "vocabulary_score": {"type": "number", "minimum": 1, "maximum": 10},
        "technical_score": {"type": "number", "minimum": 1, "maximum": 10},
        "completeness_score": {"type": "number", "minimum": 1, "maximum": 10},
        "difficulty": {"type": "string", "enum": ["A2", "B1", "B2", "C1"]},
        "category": {
            "type": "string",
            "enum": ["recommended", "shadowing", "vocabulary", "interview", "general"],
        },
        "why_useful": {"type": "string"},
        "useful_phrases": {"type": "array", "items": {"type": "string"}},
        "phrasal_verbs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "phrase": {"type": "string"},
                    "meaning": {"type": "string"},
                    "example": {"type": "string"},
                },
                "required": ["phrase", "meaning", "example"],
                "additionalProperties": False,
            },
        },
        "technical_terms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "term": {"type": "string"},
                    "simple_explanation": {"type": "string"},
                    "example": {"type": "string"},
                },
                "required": ["term", "simple_explanation", "example"],
                "additionalProperties": False,
            },
        },
        "speaking_question": {"type": "string"},
        "model_answer": {"type": "string"},
    },
    "required": [
        "importance_score",
        "shadowing_score",
        "vocabulary_score",
        "technical_score",
        "completeness_score",
        "difficulty",
        "category",
        "why_useful",
        "useful_phrases",
        "phrasal_verbs",
        "technical_terms",
        "speaking_question",
        "model_answer",
    ],
    "additionalProperties": False,
}


def _quiz_items_schema(answer_type: str, include_options: bool = False) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "question": {"type": "string"},
        "model_answer": {"type": answer_type},
    }
    required = ["question", "model_answer"]
    if include_options:
        properties["options"] = {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 4,
            "maxItems": 4,
        }
        required.append("options")
    return {
        "type": "array",
        "items": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "minItems": 3,
        "maxItems": 3,
    }


QUIZ_SCHEMA = {
    "type": "object",
    "properties": {
        "multiple_choice": _quiz_items_schema("string", include_options=True),
        "true_false": _quiz_items_schema("boolean"),
        "short_answer": _quiz_items_schema("string"),
        "speaking_prompts": _quiz_items_schema("string"),
    },
    "required": ["multiple_choice", "true_false", "short_answer", "speaking_prompts"],
    "additionalProperties": False,
}
BATCH_ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "clip_id": {"type": "integer"},
                    "importance_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "shadowing_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "vocabulary_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "technical_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "completeness_score": {"type": "number", "minimum": 1, "maximum": 10},
                    "difficulty": {"type": "string", "enum": ["A2", "B1", "B2", "C1"]},
                    "category": {
                        "type": "string",
                        "enum": [
                            "recommended",
                            "shadowing",
                            "vocabulary",
                            "interview",
                            "general",
                        ],
                    },
                    "useful_phrases": {
                        "type": "array",
                        "items": {"type": "string"},
                        "maxItems": 3,
                    },
                    "phrasal_verbs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "phrase": {"type": "string"},
                                "meaning": {"type": "string"},
                                "example": {"type": "string"},
                            },
                            "required": ["phrase", "meaning", "example"],
                            "additionalProperties": False,
                        },
                        "maxItems": 2,
                    },
                    "technical_terms": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "term": {"type": "string"},
                                "simple_explanation": {"type": "string"},
                                "example": {"type": "string"},
                            },
                            "required": ["term", "simple_explanation", "example"],
                            "additionalProperties": False,
                        },
                        "maxItems": 3,
                    },
                    "why_useful": {"type": "string"},
                },
                "required": [
                    "clip_id",
                    "importance_score",
                    "shadowing_score",
                    "vocabulary_score",
                    "technical_score",
                    "completeness_score",
                    "difficulty",
                    "category",
                    "useful_phrases",
                    "phrasal_verbs",
                    "technical_terms",
                    "why_useful",
                ],
                "additionalProperties": False,
            },
            "minItems": 1,
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}


def lm_studio_available() -> bool:
    try:
        response = httpx.get(f"{LMSTUDIO_BASE_URL}/models", timeout=2.0)
        response.raise_for_status()
        models = response.json().get("data", [])
        return any(model.get("id") == LMSTUDIO_MODEL for model in models)
    except (httpx.HTTPError, AttributeError, TypeError, ValueError):
        return False


def _parse_json(content: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError("The local model did not return valid JSON.") from exc
    if not isinstance(value, dict):
        raise RuntimeError("The local model returned JSON with an unexpected shape.")
    return value


def _response_format(name: str, schema: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "strict": True,
            "schema": schema,
        },
    }


def _http_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or response.reason_phrase
    if isinstance(payload, dict) and payload.get("error"):
        error = payload["error"]
        if isinstance(error, dict):
            return str(error.get("message") or error)
        return str(error)
    return str(payload)


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    schema_name: str,
    schema: dict[str, Any],
    max_tokens: int | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": LMSTUDIO_MODEL,
        "temperature": 0.2,
        "response_format": _response_format(schema_name, schema),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    try:
        response = httpx.post(
            f"{LMSTUDIO_BASE_URL}/chat/completions",
            json=payload,
            timeout=timeout,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return _parse_json(content)
    except httpx.HTTPStatusError as exc:
        detail = _http_error_detail(exc.response)
        raise RuntimeError(
            f"LM Studio request failed ({exc.response.status_code}): {detail}"
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(UNAVAILABLE_MESSAGE) from exc
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("LM Studio returned an unexpected response.") from exc


def analyze_clip_batch(clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not clips:
        return []
    prompt = (
        "Return exactly one analysis for every input clip_id. Each result must include clip_id, "
        "importance_score, shadowing_score, vocabulary_score, technical_score, "
        "completeness_score, difficulty, category, useful_phrases, phrasal_verbs, "
        "technical_terms, and why_useful. Do not omit clips with low practice value.\n\nClips:\n"
        f"{json.dumps(clips, ensure_ascii=False)}"
    )
    data = chat_json(
        CLIP_BATCH_PROMPT,
        prompt,
        schema_name="clip_batch_analysis",
        schema=BATCH_ANALYSIS_SCHEMA,
        max_tokens=4096,
        timeout=300.0,
    )
    results = data.get("clips")
    if not isinstance(results, list):
        raise RuntimeError("The local model returned an invalid clip analysis batch.")

    expected_ids = [clip.get("clip_id") for clip in clips]
    returned_ids = [result.get("clip_id") for result in results if isinstance(result, dict)]
    if (
        len(results) != len(clips)
        or any(not isinstance(clip_id, int) or isinstance(clip_id, bool) for clip_id in returned_ids)
        or sorted(returned_ids) != sorted(expected_ids)
    ):
        raise RuntimeError("The local model must return exactly one result for every clip_id.")
    for result in results:
        valid_scores = all(
            isinstance(result.get(field), (int, float))
            and not isinstance(result.get(field), bool)
            and 1 <= result[field] <= 10
            for field in SCORE_FIELDS
        )
        if (
            not valid_scores
            or result.get("difficulty") not in {"A2", "B1", "B2", "C1"}
            or result.get("category") not in CATEGORIES
            or not isinstance(result.get("useful_phrases"), list)
            or not isinstance(result.get("phrasal_verbs"), list)
            or not isinstance(result.get("technical_terms"), list)
            or not isinstance(result.get("why_useful"), str)
        ):
            raise RuntimeError("The local model returned invalid clip analysis fields.")
    return results


def analyze_transcript(transcript: str) -> dict[str, Any]:
    shape = (
        "Return exactly these fields: importance_score, shadowing_score, vocabulary_score, "
        "technical_score, and completeness_score (all numbers 1-10), difficulty "
        "(A2, B1, B2, or C1), category (recommended, shadowing, vocabulary, interview, or "
        "general), why_useful (string), useful_phrases (array of strings), "
        "phrasal_verbs (array of {phrase, meaning, example}), technical_terms (array "
        "of {term, simple_explanation, example}), speaking_question (string), and "
        "model_answer (string).\n\nTranscript:\n"
    )
    return chat_json(
        COACH_PROMPT,
        f"{shape}{transcript}",
        schema_name="clip_analysis",
        schema=ANALYSIS_SCHEMA,
    )


def generate_quiz(transcript: str) -> dict[str, Any]:
    prompt = (
        "Create a local English practice quiz for the transcript below. Return only "
        "valid JSON with four arrays: multiple_choice, true_false, short_answer, and "
        "speaking_prompts. Each array must contain exactly 3 objects. Every object has "
        "question and model_answer. Multiple-choice objects also have options (4 strings). "
        "True/false model answers must be booleans.\n\nTranscript:\n"
    )
    return chat_json(
        COACH_PROMPT,
        f"{prompt}{transcript}",
        schema_name="clip_quiz",
        schema=QUIZ_SCHEMA,
    )
