# Agent-Evaluation (ADK)

Evaluation des **Summarizer-Agenten** mit dem eingebauten Eval-Framework der ADK (Hands-on, Folie 185ff). Bewertet werden zwei Dinge:

- die **Trajektorie**: Ruft der Agent die richtigen Tools auf, und keine anderen?
- die **finale Antwort**: Stimmt sie inhaltlich mit einer Referenz überein, und erfüllt sie die Rubriken?

## Dateien

| Datei | Inhalt |
|---|---|
| `summarizer_agent/agent.py` | `root_agent` für die Evaluation: der echte Summarizer, ohne A2A-Critic und ohne Eventfrog-MCP |
| `summarizer_agent/summarizer_basis.evalset.json` | **Eval Set** mit vier **Eval Cases** (Schema `EvalSet` / `EvalCase` der ADK) |
| `summarizer_agent/test_config.json` | Kriterien und Schwellen |
| `../tests/test_agent_eval.py` | Integrationstests: offline (Schema, Trajektorien-Logik) und live (`-m agent_eval`) |

## Eval Cases

| Eval Case | Was geprüft wird | Erwartete Tools |
|---|---|---|
| `text_in_drei_stichpunkten` | Text in genau drei Stichpunkten zusammenfassen, Nachteile nennen | keine |
| `praeferenz_speichern` | «künftig auf Englisch, höchstens zwei Sätze» dauerhaft speichern | `save_summary_preferences` |
| `praeferenz_wird_angewendet` | gespeicherte Präferenz (vorbelegter State `user:summary_preferences`) wird angewendet | keine |
| `session_state_anzeigen` | Session-State anzeigen, gespeicherte Präferenz nennen | `show_session_state` |

Jeder Fall hat eine Referenzantwort und eigene Rubriken. Die Fälle 3 und 4 starten mit einem vorbelegten State (`session_input.state`).

## Kriterien (`test_config.json`)

| Kriterium | Typ | Schwelle | Wofür |
|---|---|---|---|
| `tool_trajectory_avg_score` | Referenz | 1.0 | Tool-Pfad `EXACT`, Argumente ignoriert (`ignore_args`): Der Text der Präferenz darf anders formuliert sein, aber kein Tool darf fehlen oder dazukommen. |
| `final_response_match_v2` | LLM-as-a-Judge | 0.6 | Antwort inhaltlich gleichwertig zur Referenz, Wortlaut frei |
| `rubric_based_final_response_quality_v1` | Rubriken + LLM-as-a-Judge | 0.8 | allgemeine Rubriken der Folie (`user_intent`, `groundedness`, `conciseness`, `tone`) plus die Rubriken des Falls |

Nicht verwendet wird `response_match_score` (ROUGE-1). Das Mass zählt Wortüberlappung und passt laut Folie für «simple factual answers with stable wording», nicht für frei formulierte Zusammenfassungen.

Das Judge-Modell ist `gemini-3.5-flash` über den Endpunkt `eu` (siehe `agent.py`). Für die Rubriken bewertet es jede Antwort fünfmal (`num_samples`), damit ein einzelnes Fehlurteil den Fall nicht kippt.

## Ausführen

Voraussetzung: `.env` und `gcloud auth application-default login` wie für die App. Ein Lauf über alle vier Fälle dauert 2–4 Minuten und kostet Gemini-Tokens.

**Web-UI** (Folie «Perform evaluation»):

```bash
uv run adk web evals --port 8030     # 8000 belegt die App
```

http://127.0.0.1:8030 öffnen → App `summarizer_agent` → Tab **Evals** → `summarizer_basis` → **Run All**. Die Kriterien lassen sich vor dem Lauf im Dialog anpassen. Unter dem Verlauf-Symbol stehen frühere Ergebnisse. Mit «From Current Session» wird ein Chat aus der UI zu einem neuen Eval Case.

**Kommandozeile:**

```bash
uv run adk eval evals/summarizer_agent evals/summarizer_agent/summarizer_basis.evalset.json \
  --config_file_path evals/summarizer_agent/test_config.json --print_detailed_results

# nur ein Fall, dreimal (Streuung des Agenten sichtbar machen)
uv run adk eval evals/summarizer_agent \
  "evals/summarizer_agent/summarizer_basis.evalset.json:praeferenz_wird_angewendet" \
  --config_file_path evals/summarizer_agent/test_config.json --num_runs 3
```

Die Ergebnisse landen in `evals/summarizer_agent/.adk/eval_history/` (nicht im Git).

**Integrationstests:**

```bash
uv run pytest tests/test_agent_eval.py                      # offline, ohne LLM (läuft immer mit)
RUN_AGENT_EVALS=1 uv run pytest -m agent_eval --no-cov      # live: Agent + Judge
```

## Was die Evaluation bisher gefunden hat

- **Unnötiger Tool-Aufruf (Trajektorie):** Bei `praeferenz_wird_angewendet` rief der Summarizer manchmal zuerst `show_session_state` auf, obwohl die Präferenz schon in seinem Prompt steht. Die Antwort war trotzdem richtig, nur die Trajektorie fiel durch (0.0). Behoben im Prompt (`app/agent_repo/summarizer_agent/prompt.py`), danach 3 von 3 Läufen ohne Tool-Aufruf.
- **Das Judge sieht den State nicht (Rubrik):** Die englische Antwort auf eine deutsche Frage wertete das Judge zuerst als Verstoss gegen `user_intent`, weil es die gespeicherte Präferenz nicht kennt. Kontext, den das Judge braucht, gehört deshalb in die Rubrik.
- **Eine Rubrik zu breit formuliert:** Die erste Fassung («gespeicherte Präferenzen haben Vorrang») wandte das Judge auch auf die Anzeige des Session-State an und verlangte dort Englisch. Fiel in 3 von 3 Läufen durch, also kein Zufall. `user_intent` beschränkt die Präferenzen jetzt ausdrücklich auf Zusammenfassungen. Rubriken sind Testcode und brauchen dieselbe Sorgfalt wie der Agent.
- **Fälle teilten sich einen Benutzer (Testaufbau):** Alle Fälle liefen zuerst mit `user_id: eval_user`. State mit `user:`-Präfix gilt für alle Sessions eines Benutzers, so gelangte die in `praeferenz_speichern` gespeicherte Präferenz in die parallel laufenden anderen Fälle. Jetzt hat jeder Fall eine eigene `user_id`, ein Offline-Test prüft das.
- **Streuung des Judges:** Einzelne Fehlurteile kommen vor. Mehr Samples (`num_samples: 5`) glätten das. Ein Fall, der nur einmal durchfällt, ist ein Hinweis; einer, der in 3 von 3 Läufen (`--num_runs 3`) durchfällt, ein Befund.

## Weiter

- Weitere Fälle am einfachsten in `adk web` aus einem Chat erzeugen («From Current Session»), danach Referenzantwort und Rubriken in der JSON-Datei ergänzen.
- `adk optimize` (Folie «ADK Optimize») kann die Instruktion des Agenten anhand fehlgeschlagener Fälle automatisch verbessern.
