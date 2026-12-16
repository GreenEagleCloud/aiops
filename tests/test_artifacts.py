"""Artifact tools: save Markdown / PDF documents (hands-on slide 119)."""

from types import SimpleNamespace

import pytest
from google.adk.artifacts import InMemoryArtifactService

from app.context.artifacts.artifact_tools import (MARKDOWN_MIME, PDF_MIME, markdown_to_pdf,
                                                  safe_filename, save_markdown_document,
                                                  save_pdf_document)

SAMPLE_MD = """# Summary – MCP

**TL;DR:** MCP standardizes tool access → fewer one-off integrations. ✅

## Key points
- Streamable HTTP, *JSON-RPC 2.0*, see [spec](https://modelcontextprotocol.io)
  - nested point with `code` and Umlaute: äöü ß „Zitat“
1. first
2. second

> quoted text

---

```python
print("hello")
```
"""


class FakeToolContext:
    """Implements only save_artifact, backed by a real InMemoryArtifactService."""

    def __init__(self) -> None:
        self.service = InMemoryArtifactService()
        self.ids = SimpleNamespace(app_name="app", user_id="u", session_id="s")

    async def save_artifact(self, filename, artifact, custom_metadata=None):
        return await self.service.save_artifact(
            app_name="app", user_id="u", session_id="s", filename=filename, artifact=artifact)

    async def load(self, filename, version=None):
        return await self.service.load_artifact(
            app_name="app", user_id="u", session_id="s", filename=filename, version=version)


@pytest.mark.parametrize(("given", "ext", "expected"), [
    ("summary", ".md", "summary.md"),
    ("My Report.pdf", ".pdf", "My_Report.pdf"),
    ("../../etc/passwd", ".md", "passwd.md"),
    ("user:notes.md", ".md", "user:notes.md"),
    ("???", ".pdf", "document.pdf"),
])
def test_safe_filename(given, ext, expected):
    assert safe_filename(given, ext) == expected


def test_markdown_to_pdf_renders_unicode_and_all_block_types():
    data = markdown_to_pdf(SAMPLE_MD, title="Zusammenfassung – Test")
    assert data.startswith(b"%PDF-")
    assert len(data) > 5_000  # embedded font subset + content


@pytest.mark.asyncio
async def test_save_markdown_document_creates_versions():
    ctx = FakeToolContext()
    first = await save_markdown_document("summary", "# A", ctx)
    second = await save_markdown_document("summary.md", "# B", ctx)
    assert first["status"] == second["status"] == "saved"
    assert (first["version"], second["version"]) == (0, 1)
    part = await ctx.load("summary.md")
    assert part.inline_data.mime_type == MARKDOWN_MIME
    assert part.inline_data.data == b"# B"
    assert (await ctx.load("summary.md", version=0)).inline_data.data == b"# A"


@pytest.mark.asyncio
async def test_save_pdf_document():
    ctx = FakeToolContext()
    result = await save_pdf_document("report", SAMPLE_MD, "Report", ctx)
    assert result["status"] == "saved" and result["filename"] == "report.pdf"
    part = await ctx.load("report.pdf")
    assert part.inline_data.mime_type == PDF_MIME
    assert part.inline_data.data.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_empty_content_is_rejected():
    ctx = FakeToolContext()
    assert (await save_markdown_document("x", "  ", ctx))["status"] == "error"
    assert (await save_pdf_document("x", "", "t", ctx))["status"] == "error"
