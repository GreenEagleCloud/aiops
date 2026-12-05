"""Upload the sample corpus (data/rag_corpus/*.md) into the RAG Engine corpus.

    uv run python scripts/seed_rag_corpus.py            # upload missing files
    uv run python scripts/seed_rag_corpus.py --dry-run  # only list the files (no GCP calls)

Uses RAG_CORPUS, or finds / creates the corpus "agentic-ai-engineering-rag" in
GOOGLE_CLOUD_PROJECT / GOOGLE_CLOUD_LOCATION (see app/context/rag/rag_engine_handler.py).
Files whose display name already exists in the corpus are skipped, so the script
can be run again after adding documents. Creating a corpus takes about a minute;
note that the RAG Engine vector database is billed while the corpus exists.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.context.rag.rag_engine_handler import rag_engine_handler  # noqa: E402

CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "rag_corpus"


async def main(dry_run: bool) -> int:
    files = sorted(CORPUS_DIR.glob("*.md"))
    print(f"{len(files)} file(s) in {CORPUS_DIR}")
    if dry_run:  # do not touch GCP: accessing the corpus would create it
        for path in files:
            print(f"  {path.name} ({path.stat().st_size} bytes)")
        return 0
    if not rag_engine_handler.available:
        print("RAG corpus not available (GOOGLE_GENAI_USE_ENTERPRISE=FALSE or no access); see the log.")
        return 1
    print(f"Corpus: {rag_engine_handler.corpus_name}")
    existing = {f["display_name"] for f in await rag_engine_handler.list_files()}
    failed = 0
    for path in files:
        if path.name in existing:
            print(f"  skip    {path.name} (already in corpus)")
            continue
        result = await rag_engine_handler.upload_file(str(path), display_name=path.name)
        ok = result["status"] == "ok"
        failed += not ok
        print(f"  {'upload ' if ok else 'FAILED '} {path.name}" + ("" if ok else f": {result['message']}"))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="only list the local files, no GCP calls")
    sys.exit(asyncio.run(main(parser.parse_args().dry_run)))
