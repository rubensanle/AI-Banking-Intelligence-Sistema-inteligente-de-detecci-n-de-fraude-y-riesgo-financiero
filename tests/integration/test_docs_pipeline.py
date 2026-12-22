"""Documentation pipeline exercised with the real Pandoc and Typst engines."""

import re
import time
from pathlib import Path

import pytest

from build_docs import SOURCE, TEMPLATE, DocumentationError, build

pytestmark = pytest.mark.integration


def test_markdown_becomes_a_verified_pdf(tmp_path: Path) -> None:
    source = tmp_path / "doc.md"
    source.write_text(
        "---\ntitle: Prueba\n---\n\n# Introducción\n\nTexto.\n\n# Fase 0: diseño\n",
        encoding="utf-8",
    )

    target, pages = build(source, TEMPLATE)

    assert target == tmp_path / "doc.pdf"
    assert pages >= 3  # Cover, table of contents and content.


def test_same_source_produces_the_same_file(tmp_path: Path) -> None:
    source = tmp_path / "doc.md"
    source.write_text("# Uno\n", encoding="utf-8")

    first = build(source, TEMPLATE)[0].read_bytes()
    time.sleep(1.1)  # PDF timestamps have a resolution of one second.

    assert build(source, TEMPLATE)[0].read_bytes() == first


def test_failed_build_preserves_the_previous_pdf(tmp_path: Path) -> None:
    source = tmp_path / "doc.md"
    source.write_text("# Uno\n\n![Falta](missing.png)\n", encoding="utf-8")
    previous = tmp_path / "doc.pdf"
    previous.write_bytes(b"previous version")

    with pytest.raises(DocumentationError):
        build(source, TEMPLATE)

    assert previous.read_bytes() == b"previous version"


def test_every_diagram_used_by_the_documentation_has_its_source() -> None:
    images = re.findall(r"!\[[^\]]*\]\((diagrams/[^)]+)\)", SOURCE.read_text(encoding="utf-8"))

    assert images
    for image in images:
        assert (SOURCE.parent / image).is_file()
        assert (SOURCE.parent / image).with_suffix(".mmd").is_file()
