"""Checks performed by the documentation generator, without the PDF engine."""

import io

import pytest
from pypdf import PdfWriter

from build_docs import DocumentationError, list_chapters, verify_pdf


def make_pdf(*chapters: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    for chapter in chapters:
        writer.add_outline_item(title=chapter, page_number=0)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_chapters_ignore_subsections_and_comments_in_code_blocks() -> None:
    markdown = "# Uno\n## Detalle\n````md\n# no\n```\n# tampoco\n````\n# Dos\n"

    assert list_chapters(markdown) == ["Uno", "Dos"]


def test_complete_pdf_is_accepted() -> None:
    assert verify_pdf(make_pdf("1 Uno", "2 Dos"), ["Uno", "Dos"]) == 1


def test_lost_chapter_is_rejected() -> None:
    with pytest.raises(DocumentationError, match="Dos"):
        verify_pdf(make_pdf("1 Uno"), ["Uno", "Dos"])


@pytest.mark.parametrize("content", [b"", b"not a pdf"])
def test_unreadable_pdf_is_rejected(content: bytes) -> None:
    with pytest.raises(DocumentationError, match="cannot be opened"):
        verify_pdf(content, ["Uno"])
