# Concept Team – Research, Lösungskonzept und Challenge

Hands-on Folie 76: *Design an AI agent team for a use case of your choice.*

## Use Case

Eine Person gibt ein Thema oder eine Fragestellung ein, zum Beispiel «Wie kann eine
Schweizer Treuhandfirma mit 20 Mitarbeitenden KI-Agenten für die Belegverarbeitung
einsetzen?». Das Team recherchiert das Thema, arbeitet daraus ein Lösungskonzept aus und
lässt es von einem unabhängigen Challenger prüfen, bis es standhält. Das Ergebnis ist ein
Konzept, das von oben nach unten aufgebaut ist (**Warum → Was → Wie → Grenzen**), mit einer
einleitenden Grafik pro Abschnitt, Quellen, Challenge-Protokoll und Recherche-Dossier. Es wird
als HTML (Corporate Design), PDF und Markdown abgelegt.

Ein einzelner Agent würde Recherche, Konzept und Kritik in einem Kontext vermischen und
sein eigenes Konzept kaum ernsthaft angreifen. Die Aufteilung auf drei Rollen trennt
Fakten, Entwurf und Prüfung.

## Rollen

| Rolle | Agent | Tools | Ausgabe |
|---|---|---|---|
| Researcher | `researcher` | `web_search_agent` (Google Search als `AgentTool`), `load_web_page`, `search_knowledge_base` (RAG Engine) | Markdown-Dossier mit nummerierten Quellen |
| Konzept-Architekt | `concept_architect` | keine, das Konzept darf nur auf dem Dossier aufbauen | strukturiertes Konzept `Concept` (Pydantic): Leiter aus Abschnitten mit Leitsatz, Grafikdaten und Details, in Revisionen mit Revisionsnotizen |
| Challenger | `challenger` | `web_search_agent` zum Faktencheck | strukturiertes Urteil `Challenge` (Pydantic): Verdict, Score, Stärken, Befunde mit Schweregrad |

Jede Rolle sieht nur die Übergabe, die ihr der Workflow gibt (`include_contents="none"`),
nicht den Chatverlauf und nicht die Gespräche der anderen Rollen. Der Challenger kann ein
eigenes Modell bekommen (`CONCEPT_CHALLENGER_MODEL`), dann ist sein Urteil unabhängiger.

## Workflow-Struktur: dynamischer Workflow

```
brief ─► researcher ─► concept_architect ─► challenger ──ACCEPT──► Abschlussdokument
                              ▲                  │                 (HTML + PDF + Markdown)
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

## Aufbau des Konzepts: Warum → Was → Wie → Grenzen

Der Architekt baut das Konzept als Leiter auf, wie ein Deep Dive: erst das Problem, dann die
Lösung als Blackbox, dann der Mechanismus, zuletzt die Grenzen.

| Stufe | Frage | Abschnitte | Grafiktyp |
|---|---|---|---|
| Warum | Was geht ohne die Lösung schief, was kostet es? | 1–2 | `beforeafter` (heute ↔ mit Lösung) oder `pressure` (Kosten- und Lasttreiber als Balken) |
| Was | Was ist die Lösung, von aussen betrachtet? | genau 1 | `blackbox` (Eingaben → Lösung → Ergebnisse, Innenleben verborgen) |
| Wie | Wie funktioniert sie, Schritt für Schritt? | 1–3 | `flow`, `cycle`, `timeline` (Phasen) oder `stack` (Schichten) |
| Grenzen | Was kostet sie, wo hört sie auf? | 1–2 | `matrix` (2×2-Abwägung) oder `compare` (Optionen mit der entscheidenden Zahl) |

Jeder Abschnitt beginnt mit seiner Stufe, dem Titel und einem **Leitsatz** (warum der Abschnitt
wichtig ist), dann folgt die **Grafik**, die das Thema einleitend darstellt, dann die Details.
Jeder Wie-Abschnitt nennt den Warum-Abschnitt, dessen Problem er löst (`serves`, im Dokument
«Löst: ↑ Warum · …»). Eine **Landkarte** am Anfang zeigt die Leiter als Grafik und alle
Leitsätze; wer nur die Leitsätze liest, versteht das ganze Konzept.

**Das LLM liefert die Daten, der Code zeichnet.** Der Architekt gibt pro Grafik nur Typ, Titel,
Bildunterschrift und Elemente (Bezeichnung, Detail, Zahl mit Einheit, Hervorhebung) zurück.
`figures.py` legt daraus die Grafik an und zeichnet sie zweimal aus derselben Zeichenliste:

- als **SVG** für Chat und HTML; die Farben sind Design-Tokens (`var(--MAIN-TEXT-color)` usw.),
  die Grafik folgt also dem hellen und dunklen Theme,
- als **Vektorgrafik im PDF** (fpdf2); die Farben werden aus `app/ui/css/variables.css`
  (helles Theme) gelesen, im Code steht kein Hex-Wert.

Lange Texte werden umbrochen und mit «…» gekürzt, Balken sind proportional zu den Zahlen auf
einer gemeinsamen Achse. Fehlen Zahlen oder haben sie verschiedene Einheiten, zeichnet der Code
die Grafik schematisch (Karten statt Balken) und schreibt das in die Grafik. Zahlen dürfen nur
aus dem Dossier stammen.

| Datei | Aufgabe |
|---|---|
| `schemas.py` | Datenvertrag `Concept` → `Section` → `Figure` → `FigureItem` |
| `ladder.py` | Leiter-Regeln: Reihenfolge, IDs und `serves` normalisieren, Strukturbefunde |
| `figures.py` | Layout pro Grafiktyp, SVG- und PDF-Ausgabe |
| `document.py` | Markdown (Grafik als Text, als SVG oder als PDF-Platzhalter), HTML, PDF |

Das **HTML-Dokument** ist eine einzelne Datei im greenEagle.cloud Corporate Design: Tokens aus
`variables.css`, IBM Plex Sans eingebettet (kein CDN), Logo, linke Navigation nach Stufen
(grauer Hover, grüner Balken für den aktiven Abschnitt), Umschalter hell/dunkel und «Nur
Leitsätze». Im Artifacts-Panel öffnet es sich in einem neuen Tab; der Server liefert es mit
`Content-Security-Policy: sandbox allow-scripts` aus, damit es nicht auf Cookies oder die API
der App zugreifen kann.

## Regeln im Code, Urteil im LLM

| Im Code (`workflow.py`, `schemas.py`) | Im LLM |
|---|---|
| Reihenfolge der Rollen | Recherche und Quellenauswahl |
| Rundenlimit `CONCEPT_MAX_ROUNDS` | Inhalt des Konzepts |
| Akzeptanz: `verdict == ACCEPT` **und** keine Blocker/Major-Befunde | Befunde und deren Schweregrad |
| Leiter-Regeln: alle vier Stufen, Leitsatz pro Abschnitt, Grafiktyp passend zur Stufe, Wie mit gültigem `serves`, eine Einheit pro Achse | Inhalt der Abschnitte und Daten der Grafiken |
| Ungültiges Challenger-Urteil: ein Wiederholungsversuch, danach Abschluss als «nicht geprüft» | |
| Ungültiges Konzept: ein Wiederholungsversuch mit den Schemafehlern; scheitert eine Überarbeitung, gilt die letzte gültige Fassung | |
| Grafiken zeichnen, Abschlussdokument bauen und als Artifact ablegen (HTML + PDF + Markdown) | |

Akzeptiert der Challenger trotz offener Major-Befunde, überstimmt ihn der Code und verlangt
eine weitere Überarbeitung. Verletzt das Konzept eine Leiter-Regel, hängt der Code einen
Befund mit dem Bereich «Struktur (Code-Prüfung)» an das Urteil des Challengers an. Damit gilt
die Akzeptanzregel auch für die Struktur, und der Architekt sieht den Befund in der Revision.

## Datenvertrag des Architekten

```python
class FigureItem(BaseModel):
    label: str; detail: str = ""
    value: float | None = None; unit: str = ""     # nur Zahlen aus dem Dossier
    before: str = ""; after: str = ""               # beforeafter
    group: str = ""                                 # blackbox: in | out | core
    accent: bool = False                            # empfohlen / Schwerpunkt

class Figure(BaseModel):
    type: Literal["beforeafter", "pressure", "blackbox", "flow", "cycle",
                  "timeline", "stack", "matrix", "compare"]
    title: str; caption: str; items: list[FigureItem]
    left_label: str = ""; right_label: str = ""; center: str = ""; x_label: str = ""; y_label: str = ""

class Section(BaseModel):
    id: str; kind: Literal["warum", "was", "wie", "grenzen"]
    title: str; lead: str; serves: str = ""; figure: Figure; body: str  # body: Markdown

class Concept(BaseModel):
    title: str; one_liner: str; sections: list[Section]
    sources: list[str]; assumptions: list[str]; revision_notes: list[str]
```

Der Challenger bekommt das Konzept als Markdown, die Grafiken als Text beschrieben (Titel,
Bildunterschrift, Elemente mit Zahlen), damit er auch die Daten der Grafiken prüfen kann.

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

Die JSON-Ausgaben von Architekt und Challenger sind Übergaben an den Workflow-Code, keine
Chat-Nachrichten. `AgentTeamHandler._is_internal_handoff` blendet strukturierte Ausgaben von
Unter-Agenten im Chat aus. Der Workflow rendert Konzept und Urteil selbst als lesbare Nachricht.

## Im Chat

Das Team erscheint in der UI als **Concept Team** (🧭). Im Chat sieht man nacheinander:

1. Fortschritt (Concept Team) und das Recherche-Dossier (Researcher)
2. das Konzept als Leiter mit den Grafiken als inline SVG (Concept Team, «Konzept v1»)
3. pro Runde das Challenge-Urteil mit Score und Befunden (Concept Team)
4. gegebenenfalls das überarbeitete Konzept
5. das Ergebnis mit den Dateien im Artifacts-Panel (HTML, PDF, Markdown)

Über dem Eingabefeld zeigt ein **Fortschritts-Panel** während des ganzen Laufs, welche
Rolle gerade arbeitet (Spinner), wartet (Kreis) oder fertig ist (Häkchen), mit dem
aktuellen Schritt und der Arbeitszeit pro Rolle, zum Beispiel
«Researcher · Google Search: «…» · 1:12». Die Daten kommen aus zwei Quellen
(`app/handlers/activity.py`):

- **explizit:** Der Workflow hängt an jede seiner Nachrichten den Status der Rollen
  (`Event.custom_metadata["activity"]`), etwa «Konzept-Architekt überarbeitet das
  Konzept (v2)».
- **abgeleitet:** Ein Tool-Aufruf zeigt, dass der Aufrufer arbeitet (Google Search,
  Webseite, Wissensbasis), eine finale Antwort eines Unter-Agenten, dass er fertig ist.

Der Handler schickt sie als WebSocket-Nachricht `{"type": "activity", ...}`. Das Panel
funktioniert auch für die anderen Agenten: Dort zeigt es Laufzeit und Tool-Aufrufe.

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
uv run pytest tests/test_concept_team.py tests/test_concept_document.py tests/test_activity.py
```

`tests/test_concept_document.py` prüft die Leiter-Regeln, jeden Grafiktyp (gültiges SVG, jedes
Element in der Grafik benannt, Text innerhalb der viewBox, keine Hex-Farben, Balken proportional,
ungewöhnliche Daten ohne Absturz), das HTML (Sprache, Marke, keine CDN, Reihenfolge Landkarte →
Abschnitte, Leitsatz vor Grafik vor Details), das PDF und die Markdown-Datei.
`tests/concept_sample.py` enthält ein Beispielkonzept mit allen Grafiktypen.

Sie prüfen die Akzeptanzregel, das Rendering und den Workflow mit Fake-Agenten: Überarbeitung
und Akzeptanz, Rundenlimit, Wiederholung bei ungültigem Urteil oder Konzept, Strukturbefunde
des Codes, die eine Überarbeitung erzwingen, und leeren Auftrag.
Ein ungültiges Urteil kann auf zwei Wegen ankommen: als ungültiges dict oder als
Schemafehler, den ADK schon im Challenger-Knoten wirft (von `ctx.run_node` als
`DynamicNodeFailError` verpackt). Beide Fälle lösen den Wiederholungsversuch aus, andere
Fehler wie ein erschöpftes Kontingent brechen den Lauf weiterhin ab.

## Grenzen

- Jede Nachricht startet einen neuen Lauf. Folgefragen zum letzten Konzept sind noch
  nicht vorgesehen.
- Hochgeladene Textdateien fliessen in den Auftrag ein, Binärdateien wie PDFs werden
  vom Team nicht gelesen.
- Die Grafiken zeigen nur, was der Architekt als Daten liefert. Der Code prüft Form und
  Einheiten, nicht, ob eine Zahl wirklich im Dossier steht; das ist Aufgabe des Challengers.
- Die Qualität der Recherche hängt von Google Search ab. Der Researcher darf nur Fakten aus
  Tool-Ergebnissen verwenden, eine Garantie gegen falsche Quellen ist das nicht.
