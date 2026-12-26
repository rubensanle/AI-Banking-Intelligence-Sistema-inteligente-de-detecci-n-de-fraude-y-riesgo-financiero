"""Build the PDF documents from their Markdown sources.

Usage:
    uv run python scripts/build_docs.py              # Markdown -> PDF
    uv run python scripts/build_docs.py --diagrams   # also re-export Mermaid (needs Node.js)
"""

import argparse
import io
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pypandoc
import typst
from pypdf import PdfReader
from pypdf.errors import PyPdfError

DOCS_DIR = Path(__file__).resolve().parents[1] / "docs"
SOURCE = DOCS_DIR / "BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md"
SOURCES = (SOURCE, DOCS_DIR / "CASE_STUDY.md")
TEMPLATE = DOCS_DIR / "pdf" / "template.typ"
MERMAID_CLI = "@mermaid-js/mermaid-cli@12.2.0"

_FENCE = re.compile(r"^(`{3,}|~{3,})")
_CHAPTER = re.compile(r"^# (.+?)\s*$")


class DocumentationError(Exception):
    """The PDF could not be generated or did not pass verification."""


def list_chapters(markdown: str) -> list[str]:
    """Return the level-1 headings, ignoring ``#`` comments inside code blocks."""
    chapters: list[str] = []
    fence = ""
    for line in markdown.splitlines():
        if match := _FENCE.match(line):
            if not fence:
                fence = match[1]
            elif match[1].startswith(fence):
                fence = ""
        elif not fence and (heading := _CHAPTER.match(line)):
            chapters.append(heading[1])
    return chapters


def render_pdf(source: Path, template: Path) -> bytes:
    """Convert Markdown into PDF bytes. Image paths are relative to the source."""
    try:
        document = pypandoc.convert_file(
            str(source),
            to="typst",
            format="markdown",
            extra_args=[
                "--standalone",
                f"--template={template}",
                "--syntax-highlighting=idiomatic",
            ],
        )
        # Passing bytes makes Typst resolve the images from ``root``.
        return bytes(
            typst.compile(document.encode(), root=str(source.parent), ignore_system_fonts=True)
        )
    except (RuntimeError, typst.TypstError) as exc:
        raise DocumentationError(f"Conversion failed: {exc}") from exc


def verify_pdf(content: bytes, chapters: Sequence[str]) -> int:
    """Open the PDF, check that every chapter is present and return the page count.

    Raises:
        DocumentationError: If the file is unreadable or a chapter is missing.
    """
    try:
        reader = PdfReader(io.BytesIO(content), strict=True)
        # Nested lists are lower levels; top-level entries are the chapters.
        titles = [item.title or "" for item in reader.outline if not isinstance(item, list)]
        pages = len(reader.pages)
    except PyPdfError as exc:
        raise DocumentationError(f"The generated PDF cannot be opened: {exc}") from exc

    missing = [c for c in chapters if not any(title.endswith(c) for title in titles)]
    if not chapters or missing:
        raise DocumentationError(f"Chapters missing from the PDF: {missing or 'all'}")
    return pages


def export_diagrams(directory: Path) -> None:
    """Export every Mermaid source to PNG with the pinned Mermaid CLI.

    Set ``PUPPETEER_EXECUTABLE_PATH`` to reuse an installed Chrome or Edge.
    """
    npx = shutil.which("npx")
    if npx is None:
        raise DocumentationError("Node.js (npx) is required to export the diagrams.")
    for diagram in sorted(directory.glob("*.mmd")):
        command = [npx, "--yes", MERMAID_CLI, "-i", diagram.name, "-o", f"{diagram.stem}.png"]
        result = subprocess.run(  # noqa: S603
            [*command, "--configFile", "mermaid.json", "--scale", "3", "--quiet"],
            cwd=directory,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            raise DocumentationError(f"Cannot export {diagram.name}: {result.stderr.strip()}")


def build(source: Path = SOURCE, template: Path = TEMPLATE) -> tuple[Path, int]:
    """Render, verify and only then replace the PDF next to its source."""
    content = render_pdf(source, template)
    pages = verify_pdf(content, list_chapters(source.read_text(encoding="utf-8")))
    target = source.with_suffix(".pdf")
    try:
        target.write_bytes(content)
    except PermissionError as exc:
        raise DocumentationError(f"Cannot write {target}. Is it open in a viewer?") from exc
    return target, pages


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return the process exit code."""
    parser = argparse.ArgumentParser(description="Build the PDF documents")
    parser.add_argument("--diagrams", action="store_true", help="re-export the Mermaid diagrams")
    arguments = parser.parse_args(argv)
    try:
        if arguments.diagrams:
            export_diagrams(DOCS_DIR / "diagrams")
        built = [build(source) for source in SOURCES]
    except DocumentationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for target, pages in built:
        print(f"{target} ({pages} pages, verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
