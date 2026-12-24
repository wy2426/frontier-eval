from __future__ import annotations

import json
import re
from typing import Any


class GradeError(ValueError):
    pass


def _norm(text: str, case_sensitive: bool = False, collapse_ws: bool = True) -> str:
    value = text.strip()
    if collapse_ws:
        value = re.sub(r"\s+", " ", value)
    if not case_sensitive:
        value = value.lower()
    return value


def _extract_number(text: str) -> float | None:
    match = re.search(r"[-+]?\d[\d,]*\.?\d*", text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def _extract_choice(text: str) -> str | None:
    stripped = text.strip()
    letter = re.search(r"\b([A-Da-d])\b", stripped)
    if letter:
        return letter.group(1).upper()
    if stripped and stripped[0].upper() in "ABCD":
        return stripped[0].upper()
    return None


def grade(
    grader: str,
    response: str | None,
    gold: str | None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grade a model response. Returns score in [0, 1], passed, and details.

    This function never invents a score for a missing response. Callers must
    treat provider failures separately from grading.
    """
    config = config or {}
    if response is None:
        return {
            "score": None,
            "passed": None,
            "grader": grader,
            "detail": "no response to grade",
        }

    name = grader.strip().lower()
    if name == "exact":
        return _grade_exact(response, gold, config)
    if name == "contains":
        return _grade_contains(response, gold, config)
    if name == "regex":
        return _grade_regex(response, gold, config)
    if name == "numeric":
        return _grade_numeric(response, gold, config)
    if name == "multiple_choice":
        return _grade_choice(response, gold, config)
    if name == "json_fields":
        return _grade_json_fields(response, gold, config)
    if name == "ungraded":
        return {
            "score": None,
            "passed": None,
            "grader": "ungraded",
            "detail": "awaiting expert review",
        }
    raise GradeError(f"unknown grader: {grader}")


def _require_gold(gold: str | None, grader: str) -> str:
    if gold is None or gold == "":
        raise GradeError(f"{grader} grader requires a gold answer")
    return gold


def _grade_exact(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    expected = _require_gold(gold, "exact")
    case_sensitive = bool(config.get("case_sensitive", False))
    matched = _norm(response, case_sensitive) == _norm(expected, case_sensitive)
    return {
        "score": 1.0 if matched else 0.0,
        "passed": matched,
        "grader": "exact",
        "detail": "matched gold" if matched else "did not match gold",
        "normalized_response": _norm(response, case_sensitive),
        "normalized_gold": _norm(expected, case_sensitive),
    }


def _grade_contains(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    expected = _require_gold(gold, "contains")
    case_sensitive = bool(config.get("case_sensitive", False))
    haystack = response if case_sensitive else response.lower()
    needle = expected if case_sensitive else expected.lower()
    matched = needle in haystack
    return {
        "score": 1.0 if matched else 0.0,
        "passed": matched,
        "grader": "contains",
        "detail": "gold substring found" if matched else "gold substring missing",
    }


def _grade_regex(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    pattern = config.get("pattern") or gold
    if not pattern:
        raise GradeError("regex grader requires grader_config.pattern or gold")
    flags = 0 if config.get("case_sensitive") else re.IGNORECASE
    matched = re.search(str(pattern), response, flags) is not None
    return {
        "score": 1.0 if matched else 0.0,
        "passed": matched,
        "grader": "regex",
        "detail": "pattern matched" if matched else "pattern did not match",
        "pattern": pattern,
    }


def _grade_numeric(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    expected_raw = _require_gold(gold, "numeric")
    expected = _extract_number(expected_raw)
    got = _extract_number(response)
    if expected is None:
        raise GradeError("numeric gold answer is not a number")
    tolerance = float(config.get("tolerance", 0))
    if got is None:
        return {
            "score": 0.0,
            "passed": False,
            "grader": "numeric",
            "detail": "no number found in response",
            "expected": expected,
        }
    matched = abs(got - expected) <= tolerance
    return {
        "score": 1.0 if matched else 0.0,
        "passed": matched,
        "grader": "numeric",
        "detail": "within tolerance" if matched else "outside tolerance",
        "expected": expected,
        "got": got,
        "tolerance": tolerance,
    }


def _grade_choice(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    expected = _require_gold(gold, "multiple_choice").strip().upper()
    got = _extract_choice(response)
    matched = got == expected
    return {
        "score": 1.0 if matched else 0.0,
        "passed": matched,
        "grader": "multiple_choice",
        "detail": "choice matched" if matched else "choice did not match",
        "expected": expected,
        "got": got,
    }


def _grade_json_fields(response: str, gold: str | None, config: dict[str, Any]) -> dict[str, Any]:
    required = config.get("fields")
    expected_obj: dict[str, Any] | None = None
    if gold:
        try:
            parsed_gold = json.loads(gold)
            if isinstance(parsed_gold, dict):
                expected_obj = parsed_gold
                required = required or list(parsed_gold.keys())
        except json.JSONDecodeError:
            pass
    if not required:
        raise GradeError("json_fields grader requires gold JSON object or grader_config.fields")

    blob = response.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", blob, re.DOTALL)
    if fence:
        blob = fence.group(1)
    else:
        start = blob.find("{")
        end = blob.rfind("}")
        if start != -1 and end != -1 and end > start:
            blob = blob[start : end + 1]
    try:
        parsed = json.loads(blob)
    except json.JSONDecodeError:
        return {
            "score": 0.0,
            "passed": False,
            "grader": "json_fields",
            "detail": "response is not valid JSON",
        }
    if not isinstance(parsed, dict):
        return {
            "score": 0.0,
            "passed": False,
            "grader": "json_fields",
            "detail": "JSON root is not an object",
        }

    hits = 0
    missing: list[str] = []
    mismatched: list[str] = []
    for field in required:
        if field not in parsed:
            missing.append(field)
            continue
        if expected_obj is not None and field in expected_obj:
            if parsed[field] != expected_obj[field]:
                mismatched.append(field)
                continue
        hits += 1
    score = hits / len(required)
    passed = hits == len(required)
    return {
        "score": score,
        "passed": passed,
        "grader": "json_fields",
        "detail": "all fields matched" if passed else "some fields missing or mismatched",
        "missing": missing,
        "mismatched": mismatched,
        "parsed": parsed,
    }
