"""Lokale Dokumente in den RAG-Engine-Korpus hochladen.

    uv run python scripts/seed_rag_corpus.py                      # Beispielkorpus data/rag_corpus/
    uv run python scripts/seed_rag_corpus.py ~/Docs/skript.pdf    # einzelne Dateien
    uv run python scripts/seed_rag_corpus.py ~/Docs/kurs/         # alle passenden Dateien eines Ordners
    uv run python scripts/seed_rag_corpus.py --dry-run ~/Docs/    # nur auflisten (keine GCP-Aufrufe)
    uv run python scripts/seed_rag_corpus.py --list               # Inhalt des Korpus anzeigen
    uv run python scripts/seed_rag_corpus.py --delete-corpus      # aufräumen (fragt nach)

Dateitypen: PDF, Markdown, Text, HTML, Word (.docx), PowerPoint (.pptx), JSON/JSONL,
höchstens 25 MB pro Datei. Ordner werden rekursiv durchsucht.

Verwendet RAG_CORPUS oder sucht bzw. erstellt den Korpus "agentic-ai-engineering-rag"
in GOOGLE_CLOUD_PROJECT / GOOGLE_CLOUD_LOCATION (app/context/rag/rag_engine_handler.py).
Dateien, deren Name schon im Korpus steht, werden übersprungen; das Skript kann also
nach dem Ergänzen von Dokumenten erneut laufen. Das Anlegen eines Korpus dauert etwa
eine Minute; die Vektordatenbank der RAG Engine kostet, solange der Korpus existiert.

Aufräumen: --delete-corpus löscht den Korpus samt Dokumenten und stellt die
RAG Engine des Projekts auf den Tier "unprovisioned". Erst das entfernt die
verwaltete Vektordatenbank (RagManagedDb, eine Spanner-Instanz), die sonst auch
ohne Korpus weiter kostet. Danach kann die App keinen Korpus mehr anlegen, bis der
Tier wieder gesetzt ist (z. B. "basic" in der Console unter RAG Engine → Settings).

Dasselbe geht in der Chat-UI: Knowledge-Agent → «RAG Docs» → «Dokumente hochladen».
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.context.rag import rag_engine_handler as rag_module  # noqa: E402
from app.context.rag.rag_engine_handler import (  # noqa: E402
    MAX_UPLOAD_BYTES,
    SUPPORTED_EXTENSIONS,
    rag_engine_handler,
)

CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "rag_corpus"


def collect(paths: list[Path]) -> tuple[list[Path], list[str]]:
    """Unterstützte Dateien aus Dateien und Ordnern (rekursiv), plus Gründe für Ausgelassenes."""
    files: list[Path] = []
    skipped: list[str] = []
    for p in paths:
        p = p.expanduser()
        candidates = sorted(c for c in p.rglob("*") if c.is_file()) if p.is_dir() else [p]
        for c in candidates:
            if not c.exists():
                skipped.append(f"{c}: nicht gefunden")
            elif c.suffix.lower() not in SUPPORTED_EXTENSIONS:
                if not p.is_dir():                    # in Ordnern still übergehen
                    skipped.append(f"{c.name}: Dateityp nicht unterstützt")
            elif c.stat().st_size > MAX_UPLOAD_BYTES:
                skipped.append(f"{c.name}: grösser als {MAX_UPLOAD_BYTES // 2**20} MB")
            elif c.stat().st_size == 0:
                skipped.append(f"{c.name}: leer")
            else:
                files.append(c)
    return files, skipped


def delete_corpus(assume_yes: bool) -> int:
    """Korpus löschen und die RagManagedDb des Projekts abbauen (Tier unprovisioned).

    Sucht den Korpus ohne rag_engine_handler, denn dessen Zugriff würde einen
    fehlenden Korpus gerade anlegen.
    """
    from agentplatform import types

    rag = rag_module._rag()
    if config.RAG_CORPUS:
        names = [config.RAG_CORPUS]
    else:
        names, token = [], None
        while True:
            page = rag.list_corpora(config=types.ListRagCorporaConfig(page_token=token))
            names += [c.name for c in page.rag_corpora or [] if c.display_name == rag_module._DISPLAY_NAME]
            token = page.next_page_token
            if not token:
                break
    tier = rag.get_config().rag_managed_db_config
    tier_name = next((k for k, v in (tier.model_dump(exclude_none=True) if tier else {}).items()), "?")
    print(f"Projekt {config.GOOGLE_CLOUD_PROJECT}, Region {config.GOOGLE_CLOUD_LOCATION}")
    print(f"  Korpora zum Löschen: {names or 'keine'}")
    print(f"  RAG-Engine-Tier: {tier_name} → unprovisioned (löscht die RagManagedDb mit allen Korpora)")
    if not assume_yes and input("Wirklich löschen? [j/N] ").strip().lower() not in ("j", "ja", "y", "yes"):
        print("Abgebrochen.")
        return 1
    for name in names:
        rag.delete_corpus(name=name)
        print(f"  gelöscht     {name}")
    if tier_name != "unprovisioned":
        rag.update_config(updated_config=types.RagEngineConfig(
            name=f"projects/{config.GOOGLE_CLOUD_PROJECT}/locations/{config.GOOGLE_CLOUD_LOCATION}/ragEngineConfig",
            rag_managed_db_config=types.RagManagedDbConfig(unprovisioned=types.RagManagedDbConfigUnprovisioned()),
        ))
        print("  Tier         unprovisioned")
    return 0


async def main(paths: list[Path], dry_run: bool, list_only: bool) -> int:
    if list_only:
        if not rag_engine_handler.available:
            print("RAG-Korpus nicht verfügbar (siehe Log).")
            return 1
        corpus = await rag_engine_handler.list_files()
        print(f"Korpus: {rag_engine_handler.corpus_name} ({len(corpus)} Datei(en))")
        for f in sorted(corpus, key=lambda f: f["display_name"] or ""):
            print(f"  {f['display_name']} ({f['size_bytes'] or '?'} Bytes)")
        return 0

    files, skipped = collect(paths or [CORPUS_DIR])
    print(f"{len(files)} Datei(en) zum Hochladen")
    for reason in skipped:
        print(f"  übersprungen  {reason}")
    if dry_run:  # GCP nicht anfassen: Der Zugriff auf den Korpus würde ihn anlegen
        for path in files:
            print(f"  {path.name} ({path.stat().st_size} Bytes)")
        return 0
    if not rag_engine_handler.available:
        print("RAG-Korpus nicht verfügbar (GOOGLE_GENAI_USE_ENTERPRISE=FALSE oder kein Zugriff); siehe Log.")
        return 1
    print(f"Korpus: {rag_engine_handler.corpus_name}")
    existing = {f["display_name"] for f in await rag_engine_handler.list_files()}
    failed = 0
    for path in files:
        if path.name in existing:
            print(f"  vorhanden     {path.name}")
            continue
        result = await rag_engine_handler.upload_file(str(path), display_name=path.name)
        ok = result["status"] == "ok"
        failed += not ok
        existing.add(path.name)
        print(f"  {'hochgeladen  ' if ok else 'FEHLER       '} {path.name}" + ("" if ok else f": {result['message']}"))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", type=Path,
                        help="Dateien oder Ordner (Standard: data/rag_corpus/)")
    parser.add_argument("--dry-run", action="store_true", help="nur auflisten, keine GCP-Aufrufe")
    parser.add_argument("--list", action="store_true", help="Dateien im Korpus anzeigen")
    parser.add_argument("--delete-corpus", action="store_true",
                        help="Korpus löschen und RagManagedDb abbauen (Tier unprovisioned)")
    parser.add_argument("--yes", action="store_true", help="ohne Rückfrage (mit --delete-corpus)")
    args = parser.parse_args()
    if args.delete_corpus:
        sys.exit(delete_corpus(args.yes))
    sys.exit(asyncio.run(main(args.paths, args.dry_run, args.list)))
