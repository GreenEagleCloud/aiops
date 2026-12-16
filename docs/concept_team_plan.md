# Concept Team – research, solution concept and challenge

Hands-on slide 76: *Design an AI agent team for a use case of your choice.*

## Use case

A person enters a topic or question, for example "How can a Swiss fiduciary firm with
20 employees use AI agents for document processing?". The team researches the topic,
works out a solution concept and has it reviewed by an independent challenger until it
holds up. The result is a concept built top-down (**Why → What → How → Limits**), with
an introductory figure per section, sources, a challenge log and the research dossier.
It is stored as HTML (corporate design), PDF and Markdown.

A single agent would mix research, concept and critique in one context and would hardly
attack its own concept seriously. Splitting the work into three roles separates facts,
draft and review.

## Roles

| Role | Agent | Tools | Output |
|---|---|---|---|
| Researcher | `researcher` | `web_search_agent` (Google Search as `AgentTool`), `load_web_page`, `search_knowledge_base` (RAG Engine) | Markdown dossier with numbered sources |
| Concept architect | `concept_architect` | none; the concept may only build on the dossier | Structured concept `Concept` (Pydantic): a ladder of sections with lead sentence, figure data and details, in revisions with revision notes |
| Challenger | `challenger` | `web_search_agent` for fact checks | Structured verdict `Challenge` (Pydantic): verdict, score, strengths, findings with severity |

Each role sees only the hand-off the workflow gives it (`include_contents="none"`), not
the chat history and not the conversations of the other roles. The challenger can get
its own model (`CONCEPT_CHALLENGER_MODEL`), which makes its verdict more independent.

## Workflow structure: dynamic workflow

```
brief ─► researcher ─► concept_architect ─► challenger ──ACCEPT──► final document
                              ▲                  │                 (HTML + PDF + Markdown)
                              └─────REVISE───────┘
                         at most CONCEPT_MAX_ROUNDS rounds (default 3)
```

Implemented as an ADK `Workflow` with one function node `concept_team_run`, which calls
the agents with `ctx.run_node()` (`app/agent_repo/concept_team/workflow.py`).

Why a dynamic workflow:

- **Loop with a stop rule:** concept ⇄ challenge is a cycle with a round limit and an
  acceptance rule. In Python code (`for` loop, `if`) this is simpler and easier to
  test than as a graph or as LLM delegation.
- **Explicit hand-offs:** the output of one role is passed to the next on purpose
  (`node_input`). In a revision the architect gets the dossier, the old concept and the
  findings; from round 2 on, the challenger gets its own findings from the previous round.
- **Predictable and testable:** the flow is deterministic. The tests replace the three
  agents with fake nodes and check the loop without LLM calls.

A collaborative workflow (coordinator with `sub_agents`) would be less predictable: the
coordinator could skip the challenge or keep looping forever.

## Structure of the concept: Why → What → How → Limits

The architect builds the concept as a ladder, like a deep dive: first the problem, then
the solution as a black box, then the mechanism, and finally the limits.

| Rung | Question | Sections | Figure type |
|---|---|---|---|
| Why (`warum`) | What goes wrong without the solution, and what does it cost? | 1–2 | `beforeafter` (today ↔ with solution) or `pressure` (cost and load drivers as bars) |
| What (`was`) | What is the solution, seen from outside? | exactly 1 | `blackbox` (inputs → solution → results, internals hidden) |
| How (`wie`) | How does it work, step by step? | 1–3 | `flow`, `cycle`, `timeline` (phases) or `stack` (layers) |
| Limits (`grenzen`) | What does it cost, and where does it stop? | 1–2 | `matrix` (2×2 trade-off) or `compare` (options with the deciding number) |

The values in brackets are the `kind` identifiers in the code. The roles write in the
language of the brief; the fixed labels of the document (e.g. «Löst: ↑ Warum») are German.

Each section starts with its rung, the title and a **lead sentence** (why the section
matters), followed by the **figure** that introduces the topic, then the details. Every
How section names the Why section whose problem it solves (`serves`, shown in the
document as «Löst: ↑ Warum · …»). A **map** at the beginning shows the ladder as a figure
together with all lead sentences; reading only the lead sentences is enough to understand
the whole concept.

**The LLM supplies the data, the code draws.** For each figure the architect returns only
type, title, caption and items (label, detail, number with unit, highlight). `figures.py`
lays out the figure and draws it twice from the same list of drawing commands:

- as **SVG** for the chat and the HTML; the colors are design tokens
  (`var(--MAIN-TEXT-color)` etc.), so the figure follows the light and dark theme,
- as **vector graphics in the PDF** (fpdf2); the colors are read from
  `app/ui/css/variables.css` (light theme), and there is no hex value in the code.

Long texts are wrapped and shortened with "…"; bars are proportional to the numbers on a
shared axis. If numbers are missing or have different units, the code draws the figure
schematically (cards instead of bars) and says so in the figure. Numbers may only come
from the dossier.

| File | Purpose |
|---|---|
| `schemas.py` | Data contract `Concept` → `Section` → `Figure` → `FigureItem` |
| `ladder.py` | Ladder rules: normalize order, IDs and `serves`; structural findings |
| `figures.py` | Layout per figure type, SVG and PDF output |
| `document.py` | Markdown (figure as text, as SVG or as PDF placeholder), HTML, PDF |

The **HTML document** is a single file in the greenEagle.cloud corporate design: tokens
from `variables.css`, IBM Plex Sans embedded (no CDN), logo, left navigation by rung (grey
hover, green bar for the active section), light/dark toggle and a "lead sentences only"
toggle. In the Artifacts panel it opens in a new tab; the server delivers it with
`Content-Security-Policy: sandbox allow-scripts`, so it cannot access cookies or the API
of the app.

## Rules in the code, judgment in the LLM

| In the code (`workflow.py`, `schemas.py`) | In the LLM |
|---|---|
| Order of the roles | Research and choice of sources |
| Round limit `CONCEPT_MAX_ROUNDS` | Content of the concept |
| Acceptance: `verdict == ACCEPT` **and** no blocker/major findings | Findings and their severity |
| Ladder rules: all four rungs, a lead sentence per section, figure type matching the rung, How with a valid `serves`, one unit per axis | Content of the sections and data of the figures |
| Invalid challenger verdict: one retry, then finish as "not reviewed" | |
| Invalid concept: one retry with the schema errors; if a revision fails, the last valid version counts | |
| Draw the figures, build the final document and store it as an artifact (HTML + PDF + Markdown) | |

If the challenger accepts despite open major findings, the code overrules it and asks for
another revision. If the concept violates a ladder rule, the code adds a finding with the
area «Struktur (Code-Prüfung)» (structure, code check) to the challenger's verdict. This
way the acceptance rule also covers the structure, and the architect sees the finding in
the revision.

## Data contract of the architect

```python
class FigureItem(BaseModel):
    label: str; detail: str = ""
    value: float | None = None; unit: str = ""     # only numbers from the dossier
    before: str = ""; after: str = ""               # beforeafter
    group: str = ""                                 # blackbox: in | out | core
    accent: bool = False                            # recommended / focus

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

The challenger gets the concept as Markdown, with the figures described as text (title,
caption, items with numbers), so it can check the figure data as well.

## Data contract of the challenger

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
    resolved: list[str]  # findings of the previous round fixed in this revision
```

The JSON outputs of architect and challenger are hand-offs to the workflow code, not chat
messages. `AgentTeamHandler._is_internal_handoff` hides structured outputs of sub-agents
in the chat. The workflow renders concept and verdict itself as readable messages.

## In the chat

The team appears in the UI as **Concept Team** (🧭). In the chat you see, in order:

1. Progress (Concept Team) and the research dossier (Researcher)
2. The concept as a ladder with the figures as inline SVG (Concept Team, «Konzept v1»)
3. Per round, the challenge verdict with score and findings (Concept Team)
4. If needed, the revised concept
5. The result, with the files in the Artifacts panel (HTML, PDF, Markdown)

Above the input field, a **progress panel** shows during the whole run which role is
working (spinner), waiting (circle) or done (check mark), with the current step and the
working time per role, for example «Researcher · Google Search: «…» · 1:12». The data
comes from two sources (`app/handlers/activity.py`):

- **Explicit:** the workflow attaches the status of the roles to each of its messages
  (`Event.custom_metadata["activity"]`), for example «Konzept-Architekt überarbeitet das
  Konzept (v2)» (concept architect revises the concept).
- **Inferred:** a tool call shows that the caller is working (Google Search, web page,
  knowledge base); a final answer of a sub-agent shows that it is done.

The handler sends them as the WebSocket message `{"type": "activity", ...}`. The panel
also works for the other agents, where it shows the run time and the tool calls.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `CONCEPT_MAX_ROUNDS` | `3` | Maximum challenge rounds (1 = no revision) |
| `CONCEPT_CHALLENGER_MODEL` | `DEFAULT_LLM_MODEL` | Model of the challenger |

All agents use Gemini with retries (5 attempts), so a single 429
(`RESOURCE_EXHAUSTED`) does not abort the whole run.

A run typically takes 4 to 6 minutes (measured: 5.6 minutes for research and two
rounds). On Cloud Run, `timeoutSeconds` in `deploy/service.yaml` is therefore set to
900 seconds, because the timeout also limits the WebSocket connection.

## Tests

```bash
uv run pytest tests/test_concept_team.py tests/test_concept_document.py tests/test_activity.py
```

`tests/test_concept_document.py` checks the ladder rules, every figure type (valid SVG,
every item named in the figure, text inside the viewBox, no hex colors, proportional bars,
unusual data without crashing), the HTML (language, brand, no CDN, order map → sections,
lead sentence before figure before details), the PDF and the Markdown file.
`tests/concept_sample.py` contains a sample concept with all figure types.

The tests check the acceptance rule, the rendering and the workflow with fake agents:
revision and acceptance, round limit, retry on an invalid verdict or concept, structural
findings of the code that force a revision, and an empty brief.
An invalid verdict can arrive in two ways: as an invalid dict, or as a schema error that
ADK already raises in the challenger node (wrapped by `ctx.run_node` as
`DynamicNodeFailError`). Both trigger the retry; other errors such as an exhausted quota
still abort the run.

## Limits

- Every message starts a new run. Follow-up questions about the last concept are not
  supported yet.
- Uploaded text files are included in the brief; binary files such as PDFs are not read
  by the team.
- The figures only show what the architect supplies as data. The code checks shape and
  units, not whether a number really appears in the dossier; that is the challenger's job.
- The quality of the research depends on Google Search. The researcher may only use facts
  from tool results, but that is no guarantee against wrong sources.
