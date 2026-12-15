"""Create concise document takeaways, with a local fallback when the LLM is unavailable."""

from __future__ import annotations

import re
from collections import Counter

from app.services.llm_service import LLMError, generate_answer

SUMMARY_SYSTEM_PROMPT = """You are PaperPulse, a document summarization assistant. Read the supplied document text and return at most 10 concise bullet points with the main ideas, findings, or qualifications. Compress related details into a single point. Do not discuss chunks or the processing pipeline. Use only the supplied text, do not invent details, and omit personal contact information. Return only the bullet points, with no introduction or conclusion."""
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
_POINT_MARKER = re.compile(r"^\s*(?:[-*•‣]|\d{1,2}[.)])\s*")
_STOP_WORDS = {
    "about", "after", "also", "and", "are", "been", "being", "between", "both", "could", "from", "have", "into",
    "more", "most", "over", "such", "than", "that", "their", "there", "these", "they", "this", "through", "under",
    "using", "very", "were", "what", "when", "where", "which", "while", "with", "would", "your", "the", "for", "but",
    "not", "you", "was", "has", "had", "its", "our", "who", "will", "can", "his", "her", "she", "him", "all", "any",
}


def _clean_for_summary(text: str) -> str:
    text = _EMAIL.sub("[contact removed]", text or "")
    text = _PHONE.sub("[phone removed]", text)
    return re.sub(r"[\t ]+", " ", text).strip()


def _sentence_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    for line in re.split(r"[\r\n|•‣]+", text):
        line = _POINT_MARKER.sub("", line).strip(" \t-–—;|")
        for sentence in re.split(r"(?<=[.!?])\s+|;\s+", line):
            sentence = re.sub(r"\s+", " ", sentence).strip(" \t,;:|-–—")
            if len(re.findall(r"[A-Za-z0-9]+", sentence)) >= 5:
                candidates.append(sentence)
    seen: set[str] = set()
    unique = []
    for candidate in candidates:
        key = re.sub(r"\W+", " ", candidate.lower()).strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _extractive_points(text: str, limit: int) -> list[str]:
    """Select informative sentences without pretending a model generated them."""
    candidates = _sentence_candidates(text)
    if not candidates:
        return []
    frequencies = Counter(
        word.lower()
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", " ".join(candidates))
        if word.lower() not in _STOP_WORDS
    )
    ranked: list[tuple[float, int, str]] = []
    for index, sentence in enumerate(candidates):
        words = [word.lower() for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", sentence) if word.lower() not in _STOP_WORDS]
        centrality = sum(1 + frequencies[word] ** 0.5 for word in words) / max(len(words), 1)
        length_quality = min(len(sentence), 220) / 220
        position_bonus = 1 / (1 + index * 0.08)
        score = centrality * 0.7 + length_quality * 0.2 + position_bonus * 0.1
        compact = sentence if len(sentence) <= 240 else sentence[:237].rsplit(" ", 1)[0] + "…"
        ranked.append((score, index, compact))
    chosen = sorted(sorted(ranked, key=lambda item: item[0], reverse=True)[:limit], key=lambda item: item[1])
    return [point for _, _, point in chosen]


def _parse_model_points(answer: str, limit: int) -> list[str]:
    lines = [re.sub(r"\s+", " ", _POINT_MARKER.sub("", line)).strip() for line in answer.splitlines()]
    points = [line for line in lines if line]
    if len(points) <= 1 and points:
        points = _sentence_candidates(points[0])
    return points[:limit]


def summarize_document(text: str, max_points: int = 10) -> dict[str, object]:
    """Return up to ten concise takeaways using the configured LLM or local fallback."""
    if not 1 <= max_points <= 10:
        raise ValueError("max_points must be between 1 and 10.")
    safe_text = _clean_for_summary(text)
    if not safe_text:
        return {"points": [], "mode": "extractive", "notice": "No readable text was found in this PDF."}
    prompt = (
        f"Summarize the following extracted document as no more than {max_points} concise main points. "
        "Combine related ideas. Do not include contact details.\n\nDOCUMENT TEXT\n" + safe_text[:60000]
    )
    try:
        points = _parse_model_points(generate_answer(SUMMARY_SYSTEM_PROMPT, prompt), max_points)
        if points:
            return {"points": points, "mode": "llm", "notice": None}
    except LLMError:
        pass
    points = _extractive_points(safe_text, max_points)
    return {
        "points": points,
        "mode": "extractive",
        "notice": "Quick extractive summary shown because the AI summary service is not configured or unavailable.",
    }
