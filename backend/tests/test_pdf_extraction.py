"""Endpoint tests using generated in-memory PDFs (no fixture files)."""

from io import BytesIO
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

# Make the backend package importable when pytest is launched from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app

client = TestClient(app)


def make_pdf(page_texts: list[str]) -> bytes:
    """Build a small text PDF in memory without a native PDF dependency."""
    objects: list[tuple[int, bytes]] = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (
            2,
            (
                f"<< /Type /Pages /Kids [{''.join(f'{4 + 2 * i} 0 R ' for i in range(len(page_texts)))}] "
                f"/Count {len(page_texts)} >>"
            ).encode("ascii"),
        ),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ]

    for index, text in enumerate(page_texts):
        page_id = 4 + 2 * index
        content_id = page_id + 1
        escaped_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = f"BT /F1 18 Tf 72 720 Td ({escaped_text}) Tj ET".encode("ascii")
        objects.append(
            (
                page_id,
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
                ).encode("ascii"),
            )
        )
        objects.append(
            (
                content_id,
                b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n"
                + content
                + b"\nendstream",
            )
        )

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0] * (len(objects) + 1)
    for object_id, body in objects:
        offsets[object_id] = len(output)
        output.extend(f"{object_id} 0 obj\n".encode("ascii"))
        output.extend(body + b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)


def make_encrypted_pdf() -> bytes:
    """Build a password-protected PDF in memory for the encryption test."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("test-password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_extracts_text_from_valid_pdf() -> None:
    response = client.post(
        "/api/documents/extract",
        files={"file": ("notes.pdf", make_pdf(["Hello PaperPulse"]), "application/pdf")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "notes.pdf"
    assert data["total_pages"] == 1
    assert data["total_words"] == 2
    assert data["extracted_text"] == "Hello PaperPulse"
    assert data["pages"][0]["page_number"] == 1
    assert data["pages"][0]["text"].strip() == "Hello PaperPulse"
    assert data["status"] == "success"


def test_rejects_non_pdf_upload() -> None:
    response = client.post(
        "/api/documents/extract",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 415
    assert ".pdf" in response.json()["detail"]


def test_rejects_empty_or_unreadable_pdf() -> None:
    empty_upload = client.post(
        "/api/documents/extract",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    unreadable_upload = client.post(
        "/api/documents/extract",
        files={"file": ("broken.pdf", b"not a PDF", "application/pdf")},
    )

    assert empty_upload.status_code == 422
    assert unreadable_upload.status_code == 422
    assert "stack" not in unreadable_upload.text.lower()


def test_extracts_text_from_multiple_pages_and_handles_blank_pages() -> None:
    response = client.post(
        "/api/documents/extract",
        files={
            "file": (
                "multi.pdf",
                make_pdf(["First page", "", "Third page"]),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_pages"] == 3
    assert data["total_words"] == 4
    assert len(data["pages"]) == 3
    assert data["pages"][1] == {"page_number": 2, "text": ""}
    assert data["pages"][2]["text"].startswith("Third page")


def test_valid_pdf_without_text_returns_no_text_status() -> None:
    response = client.post(
        "/api/documents/extract",
        files={"file": ("blank.pdf", make_pdf([""]), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "no_text"
    assert response.json()["extracted_text"] == ""


def test_valid_pdf_without_pages_returns_no_text_status() -> None:
    response = client.post(
        "/api/documents/extract",
        files={"file": ("empty-pages.pdf", make_pdf([]), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["total_pages"] == 0
    assert response.json()["status"] == "no_text"


def test_rejects_encrypted_pdf_without_password() -> None:
    response = client.post(
        "/api/documents/extract",
        files={
            "file": ("locked.pdf", make_encrypted_pdf(), "application/pdf"),
        },
    )

    assert response.status_code == 422
    assert "password-protected" in response.json()["detail"]
