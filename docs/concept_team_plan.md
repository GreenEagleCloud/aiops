# Concept Team – Research, Lösungskonzept und Challenge

Hands-on Folie 76: *Design an AI agent team for a use case of your choice.*

## Use Case

Eine Person gibt ein Thema oder eine Fragestellung ein, zum Beispiel «Wie kann eine
Schweizer Treuhandfirma mit 20 Mitarbeitenden KI-Agenten für die Belegverarbeitung
einsetzen?». Das Team recherchiert das Thema, arbeitet daraus ein Lösungskonzept aus und
lässt es von einem unabhängigen Challenger prüfen, bis es standhält. Das Ergebnis ist ein
Konzept mit Quellen, Challenge-Protokoll und Recherche-Dossier, abgelegt als Markdown und PDF.

Ein einzelner Agent würde Recherche, Konzept und Kritik in einem Kontext vermischen und
sein eigenes Konzept kaum ernsthaft angreifen. Die Aufteilung auf drei Rollen trennt
Fakten, Entwurf und Prüfung.

## Rollen

| Rolle | Agent | Tools | Ausgabe |
|---|---|---|---|
| Researcher | `researcher` | `web_search_agent` (Google Search als `AgentTool`), `load_web_page`, `search_knowledge_base` (RAG Engine) | Markdown-Dossier mit nummerierten Quellen |
| Konzept-Architekt | `concept_architect` | keine, das Konzept darf nur auf dem Dossier aufbauen | Markdown-Konzept mit festen Abschnitten, in Revisionen mit Revisionsnotizen |
| Challenger | `challenger` | `web_search_agent` zum Faktencheck | strukturiertes Urteil `Challenge` (Pydantic): Verdict, Score, Stärken, Befunde mit Schweregrad |

Jede Rolle sieht nur die Übergabe, die ihr der Workflow gibt (`include_contents="none"`),
nicht den Chatverlauf und nicht die Gespräche der anderen Rollen. Der Challenger kann ein
eigenes Modell bekommen (`CONCEPT_CHALLENGER_MODEL`), dann ist sein Urteil unabhängiger.

## Workflow-Struktur: dynamischer Workflow

```
brief ─► researcher ─► concept_architect ─► challenger ──ACCEPT──► Abschlussdokument
                              ▲                  │                 (Markdown + PDF)
                              └─────REVISE───────┘
                         höchstens CONCEPT_MAX_ROUNDS Runden (Standard 3)
```

Umgesetzt als ADK `Workflow` mit einem Funktionsknoten `concept_team_run`, der die Agenten
mit `ctx.run_node()` aufruft (`app/agent_repo/concept_team/workflow.py`).

Gründe für den dynamischen Workflow:

- **Schleife mit Abbruchregel:** Konzept ⇄ Challenge ist ein Zyklus mit Rundenlimit und
  einer Akzeptanzregel. Das ist in Python-Code (`for`-Schleife, `if`) einfacher und
  prüfbarer als als Graph oder als LLM-Delegation.
- **Explizite Übergaben:** Die Ausgabe einer Rolle wird gezielt der nächsten übergeben
  (`node_input`). Der Architekt bekommt in der Revision Dossier, altes Konzept und Befunde,
  der Challenger ab Runde 2 seine eigenen Befunde der Vorrunde.
- **Vorhersehbar und testbar:** Der Ablauf ist deterministisch. Die Tests ersetzen die drei
  Agenten durch Fake-Knoten und prüfen die Schleife ohne LLM-Aufrufe.

Ein kollaborativer Workflow (Koordinator mit `sub_agents`) wäre weniger vorhersehbar: Der
Koordinator könnte die Challenge überspringen oder endlos weiterschleifen.

## Regeln im Code, Urteil im LLM

| Im Code (`workflow.py`, `schemas.py`) | Im LLM |
|---|---|
| Reihenfolge der Rollen | Recherche und Quellenauswahl |
| Rundenlimit `CONCEPT_MAX_ROUNDS` | Inhalt des Konzepts |
| Akzeptanz: `verdict == ACCEPT` **und** keine Blocker/Major-Befunde | Befunde und deren Schweregrad |
| Ungültiges Challenger-Urteil: ein Wiederholungsversuch, danach Abschluss als «nicht geprüft» | |
| Abschlussdokument und Ablage als Artifact (Markdown + PDF) | |

Akzeptiert der Challenger trotz offener Major-Befunde, überstimmt ihn der Code und verlangt
eine weitere Überarbeitung.

## Datenvertrag des Challengers

```python
class Finding(BaseModel):
    severity: Literal["blocker", "major", "minor"]
    area: str            # evidence, feasibility, costs, risks, ...
    issue: str
    recommendation: str

class Challenge(BaseModel):
    verdict: Literal["ACCEPT", "REVISE"]
    score: int           # 1–10
    summary: str
    strengths: list[str]
    findings: list[Finding]
    resolved: list[str]  # in der Revision behobene Befunde der Vorrunde
```

Das JSON des Challengers ist eine Übergabe an den Workflow-Code, keine Chat-Nachricht.
`AgentTeamHandler._is_internal_handoff` blendet strukturierte Ausgaben von Unter-Agenten im
Chat aus. Der Workflow rendert das Urteil selbst als lesbare Nachricht.

## Im Chat

Das Team erscheint in der UI als **Concept Team** (🧭). Im Chat sieht man nacheinander:

1. Fortschritt (Concept Team) und das Recherche-Dossier (Researcher)
2. das Konzept (Concept Architect)
3. pro Runde das Challenge-Urteil mit Score und Befunden (Concept Team)
4. gegebenenfalls das überarbeitete Konzept
5. das Ergebnis mit Links ins Artifacts-Panel

## Konfiguration

| Variable | Standard | Zweck |
|---|---|---|
| `CONCEPT_MAX_ROUNDS` | `3` | maximale Challenge-Runden (1 = keine Überarbeitung) |
| `CONCEPT_CHALLENGER_MODEL` | `DEFAULT_LLM_MODEL` | Modell des Challengers |

Alle Agenten nutzen Gemini mit Retries (5 Versuche), damit ein einzelner 429
(`RESOURCE_EXHAUSTED`) nicht den ganzen Lauf abbricht.

Ein Lauf dauert typischerweise 4 bis 6 Minuten (gemessen: 5,6 Minuten für Recherche und
zwei Runden). Auf Cloud Run ist `timeoutSeconds` in `deploy/service.yaml` deshalb auf
900 Sekunden gesetzt, weil das Timeout auch die WebSocket-Verbindung begrenzt.

## Tests

```bash
uv run pytest tests/test_concept_team.py
```

Sie prüfen die Akzeptanzregel, das Rendering und den Workflow mit Fake-Agenten: Überarbeitung
und Akzeptanz, Rundenlimit, Wiederholung bei ungültigem Urteil und leeren Auftrag.
Ein ungültiges Urteil kann auf zwei Wegen ankommen: als ungültiges dict oder als
Schemafehler, den ADK schon im Challenger-Knoten wirft (von `ctx.run_node` als
`DynamicNodeFailError` verpackt). Beide Fälle lösen den Wiederholungsversuch aus, andere
Fehler wie ein erschöpftes Kontingent brechen den Lauf weiterhin ab.

## Grenzen

- Jede Nachricht startet einen neuen Lauf. Folgefragen zum letzten Konzept sind noch
  nicht vorgesehen.
- Hochgeladene Textdateien fliessen in den Auftrag ein, Binärdateien wie PDFs werden
  vom Team nicht gelesen.
- Die Qualität der Recherche hängt von Google Search ab. Der Researcher darf nur Fakten aus
  Tool-Ergebnissen verwenden, eine Garantie gegen falsche Quellen ist das nicht.
