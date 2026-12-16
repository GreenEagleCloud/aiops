"""Artifact tools: save Markdown and PDF documents with the artifact service.

Artifacts are named, versioned binary objects (``types.Part`` with inline data)
managed by the Runner's artifact service: ``GcsArtifactService`` in this app,
stored as ``gs://<bucket>/<app>/<user>/<session>/<filename>/<version>``.
Every save of the same filename creates a new version.

- ``save_markdown_document`` → ``text/markdown``
- ``save_pdf_document``      → ``application/pdf``, rendered from Markdown with fpdf2
- loading is done with ADK's built-in ``load_artifacts`` tool, which lists the
  session's artifacts to the model and loads the requested ones into the request.

Filenames are session-scoped. A ``user:`` prefix (e.g. ``user:report.pdf``)
stores the artifact in the user namespace, so it is available in all sessions.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import cache
from pathlib import Path

import structlog
from fpdf import FPDF
from google.adk.tools import ToolContext
from google.genai import types

logger = structlog.get_logger(__name__)

MARKDOWN_MIME = "text/markdown"
PDF_MIME = "application/pdf"

_FONT_DIR = Path(__file__).parent / "fonts"  # IBM Plex Sans (SIL OFL), see IBM-Plex-Sans-OFL.txt
_FONT = "PlexSans"
_USER_PREFIX = "user:"
_MAX_CHARS = 200_000


def safe_filename(filename: str, extension: str) -> str:
    """Return a safe artifact filename with *extension* (keeps a ``user:`` prefix)."""
    prefix = _USER_PREFIX if filename.startswith(_USER_PREFIX) else ""
    name = Path(filename.removeprefix(_USER_PREFIX).strip()).name  # no directories
    stem = re.sub(r"[^\w\-. ]+", "", Path(name).stem, flags=re.UNICODE).strip(" .") or "document"
    return f"{prefix}{stem.replace(' ', '_')[:80]}{extension}"


# ── Markdown → PDF ───────────────────────────────────────────────────────────

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_HEADING_SIZES = {1: 18, 2: 15, 3: 13, 4: 12, 5: 11, 6: 11}


@cache
def _supported_codepoints() -> frozenset[int]:
    from fontTools.ttLib import TTFont

    return frozenset(TTFont(_FONT_DIR / "IBMPlexSans-Regular.ttf").getBestCmap())


def _clean_inline(text: str) -> str:
    """Prepare one line for fpdf2's markdown mode (only **bold** is kept)."""
    text = _LINK.sub(r"\1 (\2)", text)                       # [t](url) → t (url)
    text = re.sub(r"`([^`]*)`", r"\1", text)                 # inline code
    text = re.sub(r"(?<!\*)\*(?!\*)([^*]+)(?<!\*)\*(?!\*)", r"\1", text)  # *italic*
    text = text.replace("__", "").replace("--", "–")         # fpdf2 markers for italic / underline
    return clean_pdf_text(text)


def clean_pdf_text(text: str) -> str:
    """Drop characters the embedded font cannot draw (e.g. emoji)."""
    supported = _supported_codepoints()
    return "".join(c for c in text if ord(c) in supported or c in "\n\t")


# A line "[[figure:key]]" is replaced by a drawing: key → (draw, height).
# draw(pdf, x_mm, y_mm, width_mm) draws at that position, height(width_mm) is its height in mm.
_FIGURE = re.compile(r"^\[\[figure:([\w-]+)\]\]$")
FigureDrawers = dict[str, tuple[Callable[[FPDF, float, float, float], float], Callable[[float], float]]]


def markdown_to_pdf(markdown: str, title: str = "", figures: FigureDrawers | None = None) -> bytes:
    """Render simple Markdown (headings, lists, paragraphs, **bold**, rules) to PDF bytes.

    ``figures`` draws vector graphics in place of ``[[figure:key]]`` lines.
    """
    pdf = FPDF(format="A4")
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(auto=True, margin=18)
    regular, bold = str(_FONT_DIR / "IBMPlexSans-Regular.ttf"), str(_FONT_DIR / "IBMPlexSans-Bold.ttf")
    pdf.add_font(_FONT, "", regular)
    pdf.add_font(_FONT, "I", regular)   # no italic face shipped
    pdf.add_font(_FONT, "B", bold)
    pdf.add_font(_FONT, "BI", bold)
    if title:
        pdf.set_title(title)
    pdf.add_page()

    def para(text: str, size: float = 11, style: str = "", indent: float = 0, bullet: str = "") -> None:
        pdf.set_font(_FONT, style, size)
        pdf.set_x(pdf.l_margin + indent)
        if bullet:
            pdf.cell(6, size * 0.55, bullet)
        pdf.multi_cell(0, size * 0.55, _clean_inline(text), markdown=True, align="L",  # no wide gaps
                       new_x="LMARGIN", new_y="NEXT")

    if title:
        para(title, size=20, style="B")
        pdf.ln(4)

    in_code = False
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            pdf.set_font(_FONT, "", 9)
            pdf.set_fill_color(240, 240, 240)
            pdf.multi_cell(0, 5, _clean_inline(line) or " ", fill=True, new_x="LMARGIN", new_y="NEXT")
            continue
        if (m := _FIGURE.match(line.strip())) and figures and m.group(1) in figures:
            draw, height = figures[m.group(1)]
            width = pdf.w - pdf.l_margin - pdf.r_margin
            if pdf.get_y() + height(width) > pdf.page_break_trigger:
                pdf.add_page()
            y = pdf.get_y() + 2
            pdf.set_y(y + draw(pdf, pdf.l_margin, y, width) + 2)
        elif not line.strip():
            pdf.ln(3)
        elif re.fullmatch(r"\s*([-*_])\s*(\1\s*){2,}", line):
            pdf.ln(2)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(3)
        elif m := _HEADING.match(line):
            pdf.ln(2)
            para(m.group(2).replace("**", ""), size=_HEADING_SIZES[len(m.group(1))], style="B")
            pdf.ln(1)
        elif m := _BULLET.match(line):
            para(m.group(2), indent=4 + len(m.group(1)) * 2, bullet="•")
        elif m := _NUMBERED.match(line):
            para(m.group(3), indent=4 + len(m.group(1)) * 2, bullet=f"{m.group(2)}.")
        elif re.fullmatch(r"\s*\|.*\|\s*", line):            # table row → cells in one line
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            para("  ·  ".join(cells), size=10)
        elif line.lstrip().startswith(">"):
            pdf.set_text_color(90, 90, 90)
            para(line.lstrip("> "), indent=6)
            pdf.set_text_color(0, 0, 0)
        else:
            para(line)
    return bytes(pdf.output())


# ── Tools ────────────────────────────────────────────────────────────────────

async def _save(tool_context: ToolContext, filename: str, data: bytes, mime: str) -> dict:
    try:
        version = await tool_context.save_artifact(
            filename=filename,
            artifact=types.Part(inline_data=types.Blob(mime_type=mime, data=data, display_name=filename)),
        )
    except Exception as e:  # noqa: BLE001 - report to the model instead of failing the turn
        logger.warning("Saving artifact failed", filename=filename, exc_info=True)
        return {"status": "error", "error": str(e)}
    logger.info("Artifact saved", filename=filename, version=version, mime_type=mime, size=len(data))
    return {"status": "saved", "filename": filename, "version": version,
            "mime_type": mime, "size_bytes": len(data)}


async def save_markdown_document(filename: str, content: str, tool_context: ToolContext) -> dict:
    """Save a Markdown document (e.g. a summary or report) as a downloadable file.

    Saving again with the same filename creates a new version.

    Args:
        filename: File name, e.g. "summary_mcp.md" (".md" is added if missing).
            Prefix with "user:" to keep the file across all sessions of the user.
        content: The complete Markdown text of the document.

    Returns:
        status, the stored filename and its version number.
    """
    if not content.strip():
        return {"status": "error", "error": "empty content"}
    name = safe_filename(filename, ".md")
    return await _save(tool_context, name, content[:_MAX_CHARS].encode("utf-8"), MARKDOWN_MIME)


async def save_pdf_document(filename: str, content: str, title: str, tool_context: ToolContext) -> dict:
    """Save a document as a downloadable PDF file, rendered from Markdown.

    Supports headings, bullet and numbered lists, paragraphs, **bold**, quotes and
    code blocks. Saving again with the same filename creates a new version.

    Args:
        filename: File name, e.g. "summary_mcp.pdf" (".pdf" is added if missing).
            Prefix with "user:" to keep the file across all sessions of the user.
        content: The document body as Markdown (without the title).
        title: Title printed at the top of the first page; may be empty.

    Returns:
        status, the stored filename and its version number.
    """
    if not content.strip():
        return {"status": "error", "error": "empty content"}
    name = safe_filename(filename, ".pdf")
    try:
        data = markdown_to_pdf(content[:_MAX_CHARS], title=title.strip())
    except Exception as e:  # noqa: BLE001
        logger.warning("PDF rendering failed", filename=name, exc_info=True)
        return {"status": "error", "error": f"PDF rendering failed: {e}"}
    return await _save(tool_context, name, data, PDF_MIME)


__all__ = ["save_markdown_document", "save_pdf_document", "markdown_to_pdf", "clean_pdf_text", "safe_filename"]
