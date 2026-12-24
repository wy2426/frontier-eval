from __future__ import annotations

import pytest

from frontiereval.graders import GradeError, grade


def test_exact_match_normalizes_whitespace_and_case():
    result = grade("exact", "  Photosynthesis ", "photosynthesis")
    assert result["passed"] is True
    assert result["score"] == 1.0


def test_exact_mismatch():
    result = grade("exact", "respiration", "photosynthesis")
    assert result["passed"] is False
    assert result["score"] == 0.0


def test_contains():
    result = grade("contains", "The process is photosynthesis.", "photosynthesis")
    assert result["passed"] is True


def test_numeric_tolerance():
    result = grade("numeric", "about 0.875 liters", "0.875", {"tolerance": 0.001})
    assert result["passed"] is True
    miss = grade("numeric", "0.5", "0.875", {"tolerance": 0.001})
    assert miss["passed"] is False


def test_multiple_choice_extracts_letter():
    result = grade("multiple_choice", "The answer is B.", "B")
    assert result["passed"] is True
    assert result["got"] == "B"


def test_regex():
    result = grade("regex", "ada@example.com", None, {"pattern": r"^[^@]+@example\.com$"})
    assert result["passed"] is True


def test_json_fields_partial_credit():
    result = grade(
        "json_fields",
        '{"city": "Paris", "country": "Spain"}',
        '{"city": "Paris", "country": "France"}',
    )
    assert result["passed"] is False
    assert result["score"] == 0.5
    assert "country" in result["mismatched"]


def test_json_fields_from_fenced_block():
    result = grade(
        "json_fields",
        "```json\n{\"city\": \"Paris\", \"country\": \"France\"}\n```",
        '{"city": "Paris", "country": "France"}',
    )
    assert result["passed"] is True


def test_missing_response_is_not_scored():
    result = grade("exact", None, "yes")
    assert result["score"] is None
    assert result["passed"] is None


def test_unknown_grader():
    with pytest.raises(GradeError):
        grade("magic", "x", "x")


def test_ungraded_waits_for_expert():
    result = grade("ungraded", "anything", None)
    assert result["score"] is None
