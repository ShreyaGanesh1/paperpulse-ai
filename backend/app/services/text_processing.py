"""Text cleanup, section detection, and overlap-aware chunk generation."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150


@dataclass
class TextSection:
    title: str | None
    text: str
    page_number: int | None = None


def clean_text(text: str) -> str:
    """Normalize extracted text while retaining paragraphs and punctuation."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(char for char in text if char in "\n\r\t" or unicodedata.category(char) != "Cc")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[\t\f\v ]+", " ", line).strip() for line in text.split("\n")]
    result: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if result and not blank:
                result.append("")
            blank = True
        else:
            result.append(line)
            blank = False
    return "\n".join(result).strip()


_NUMBERED = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+\S.*|chapter\s+\d+\b.*|part\s+[ivxlcdm\d]+\b.*)$", re.I)
_NAMED = re.compile(r"^(?:abstract|introduction|background|method(?:s|ology)?|results?|discussion|conclusion|references|acknowledg(?:e)?ments|appendix(?:\s+[A-Z0-9]+)?)\s*:?[.]?$", re.I)


def _is_heading(line: str, previous_blank: bool, next_blank: bool) -> bool:
    if len(line) > 120 or not line.strip():
        return False
    if _NUMBERED.match(line) or _NAMED.match(line):
        return True
    words = line.split()
    if len(words) <= 12 and len(line) <= 90 and (previous_blank or next_blank):
        letters = [c for c in line if c.isalpha()]
        return bool(letters) and (line.isupper() or (len(words) >= 2 and line == line.title() and len(words) <= 9))
    return False


def identify_sections(text: str, page_texts: list[tuple[int, str]] | None = None) -> list[TextSection]:
    """Split at recognizable headings; unheaded documents form one section."""
    if page_texts is not None:
        sections: list[TextSection] = []
        current_title: str | None = None
        current_lines: list[str] = []
        current_page: int | None = None
        for page_number, page_text in page_texts:
            cleaned = clean_text(page_text)
            lines = cleaned.splitlines()
            for i, line in enumerate(lines):
                if _is_heading(line, i == 0 or not lines[i - 1].strip(), i == len(lines) - 1 or not lines[i + 1].strip()):
                    body = "\n".join(current_lines).strip()
                    if body or current_title:
                        sections.append(TextSection(current_title, body, current_page))
                    current_title = line
                    current_lines = []
                    current_page = page_number
                else:
                    if line.strip() and current_page is None:
                        current_page = page_number
                    current_lines.append(line)
        body = "\n".join(current_lines).strip()
        if body or current_title:
            sections.append(TextSection(current_title, body, current_page))
        return sections

    cleaned = clean_text(text)
    if not cleaned:
        return []
    lines = cleaned.splitlines()
    sections = []
    title: str | None = None
    body: list[str] = []
    for i, line in enumerate(lines):
        if _is_heading(line, i == 0 or not lines[i - 1].strip(), i == len(lines) - 1 or not lines[i + 1].strip()):
            content = "\n".join(body).strip()
            if content or title:
                sections.append(TextSection(title, content))
            title, body = line, []
        else:
            body.append(line)
    content = "\n".join(body).strip()
    if content or title:
        sections.append(TextSection(title, content))
    return sections or [TextSection(None, cleaned)]


def _split_long(text: str, limit: int, overlap: int) -> list[str]:
    """Split oversized paragraphs on sentence boundaries then whitespace."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            if current:
                pieces.append(current)
                current = ""
            step = limit - overlap
            for start in range(0, len(sentence), step):
                pieces.append(sentence[start:start + limit])
        elif not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= limit:
            current += " " + sentence
        else:
            pieces.append(current)
            current = sentence
    if current:
        pieces.append(current)
    return pieces


def chunk_section(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[str]:
    """Pack paragraphs into chunks, using bounded character overlap."""
    if chunk_size < 1 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("chunk_size must be positive and 0 <= overlap < chunk_size")
    cleaned = clean_text(text)
    if not cleaned:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    units = [unit for p in paragraphs for unit in _split_long(p, chunk_size, overlap)]
    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}" if current else unit
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        if current:
            chunks.append(current)
        prefix = current[-overlap:].lstrip() if current and overlap else ""
        if prefix == unit or (prefix and unit.startswith(prefix)):
            prefix = ""
        separator = "\n" if prefix else ""
        if prefix and len(prefix) + 1 + len(unit) <= chunk_size:
            current = prefix + separator + unit
        else:
            current = unit
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk.strip()]
