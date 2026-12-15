"""Concise document-summary tests, independent of a paid LLM API."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.llm_service import LLMError
from app.services import summarizer_service
from app.services.summarizer_service import summarize_document


def test_llm_summary_is_limited_to_ten_points_and_redacts_contact_details(monkeypatch) -> None:
    captured = {}

    def generate(system, prompt):
        captured["system"] = system
        captured["prompt"] = prompt
        return "\n".join(f"- Main finding number {index} is supported by the report." for index in range(1, 14))

    monkeypatch.setattr(summarizer_service, "generate_answer", generate)
    result = summarize_document("Contact researcher@example.com. Results show improved recall.")
    assert result["mode"] == "llm"
    assert len(result["points"]) == 10
    assert "researcher@example.com" not in captured["prompt"]
    assert "at most 10 concise bullet points" in captured["system"]


def test_missing_llm_uses_local_extractive_fallback_and_removes_pii(monkeypatch) -> None:
    def unavailable(*args):
        raise LLMError("not configured", 503)

    monkeypatch.setattr(summarizer_service, "generate_answer", unavailable)
    text = ""
    for index in range(15):
        text += f"The research team developed approach {index} and measured reliable improvements in test performance.\n"
    text += "Contact: researcher@example.com | Phone: +1 (555) 123-4567"
    result = summarize_document(text)
    assert result["mode"] == "extractive"
    assert 0 < len(result["points"]) <= 10
    assert all("@" not in point and "123-4567" not in point for point in result["points"])
    assert result["notice"]


def test_summary_handles_empty_text_and_validates_point_limit() -> None:
    assert summarize_document("\n \t") == {
        "points": [], "mode": "extractive", "notice": "No readable text was found in this PDF."
    }
    with pytest.raises(ValueError):
        summarize_document("text", max_points=11)
