# Agent evaluation (ADK)

Evaluation of the **summarizer agent** with ADK's built-in eval framework (hands-on, slide 185ff). Two things are assessed:

- the **trajectory**: does the agent call the right tools, and no others?
- the **final response**: does it match a reference answer in content, and does it meet the rubrics?

## Files

| File | Content |
|---|---|
| `summarizer_agent/agent.py` | `root_agent` for the evaluation: the real summarizer, without the A2A critic and without the Eventfrog MCP |
| `summarizer_agent/summarizer_basis.evalset.json` | **Eval set** with four **eval cases** (ADK schema `EvalSet` / `EvalCase`) |
| `summarizer_agent/test_config.json` | Criteria and thresholds |
| `../tests/test_agent_eval.py` | Integration tests: offline (schema, trajectory logic) and live (`-m agent_eval`) |

## Eval cases

The case IDs are German because the eval cases themselves (prompts, reference answers) are in German.

| Eval case | What is checked | Expected tools |
|---|---|---|
| `text_in_drei_stichpunkten` | Summarize a text in exactly three bullet points and name the drawbacks | none |
| `praeferenz_speichern` | Save "from now on in English, at most two sentences" permanently | `save_summary_preferences` |
| `praeferenz_wird_angewendet` | A saved preference (pre-filled state `user:summary_preferences`) is applied | none |
| `session_state_anzeigen` | Show the session state and name the saved preference | `show_session_state` |

Each case has a reference answer and its own rubrics. Cases 3 and 4 start with a pre-filled state (`session_input.state`).

## Criteria (`test_config.json`)

| Criterion | Type | Threshold | Purpose |
|---|---|---|---|
| `tool_trajectory_avg_score` | Reference | 1.0 | Tool path `EXACT`, arguments ignored (`ignore_args`): the wording of the preference may differ, but no tool may be missing or added. |
| `final_response_match_v2` | LLM-as-a-judge | 0.6 | Response equivalent to the reference in content; wording is free |
| `rubric_based_final_response_quality_v1` | Rubrics + LLM-as-a-judge | 0.8 | General rubrics from the slide (`user_intent`, `groundedness`, `conciseness`, `tone`) plus the rubrics of the case |

`response_match_score` (ROUGE-1) is not used. It counts word overlap and, according to the slide, fits "simple factual answers with stable wording", not freely worded summaries.

The judge model is `gemini-3.5-flash` via the `eu` endpoint (see `agent.py`). For the rubrics it rates each response five times (`num_samples`), so a single wrong verdict does not flip the case.

## Run

Prerequisites: `.env` and `gcloud auth application-default login`, as for the app. A run over all four cases takes 2–4 minutes and costs Gemini tokens.

**Web UI** (slide "Perform evaluation"):

```bash
uv run adk web evals --port 8030     # the app uses port 8000
```

Open http://127.0.0.1:8030 → app `summarizer_agent` → tab **Evals** → `summarizer_basis` → **Run All**. You can adjust the criteria in the dialog before the run. The history icon shows earlier results. "From Current Session" turns a chat from the UI into a new eval case.

**Command line:**

```bash
uv run adk eval evals/summarizer_agent evals/summarizer_agent/summarizer_basis.evalset.json \
  --config_file_path evals/summarizer_agent/test_config.json --print_detailed_results

# a single case, three times (shows how much the agent varies)
uv run adk eval evals/summarizer_agent \
  "evals/summarizer_agent/summarizer_basis.evalset.json:praeferenz_wird_angewendet" \
  --config_file_path evals/summarizer_agent/test_config.json --num_runs 3
```

Results are stored in `evals/summarizer_agent/.adk/eval_history/` (not in Git).

**Integration tests:**

```bash
uv run pytest tests/test_agent_eval.py                      # offline, no LLM (always runs)
RUN_AGENT_EVALS=1 uv run pytest -m agent_eval --no-cov      # live: agent + judge
```

## What the evaluation has found so far

- **Unnecessary tool call (trajectory):** In `praeferenz_wird_angewendet` the summarizer sometimes called `show_session_state` first, although the preference is already in its prompt. The answer was still correct; only the trajectory failed (0.0). Fixed in the prompt (`app/agent_repo/summarizer_agent/prompt.py`); afterwards 3 of 3 runs made no tool call.
- **The judge does not see the state (rubric):** The judge first rated the English answer to a German question as a violation of `user_intent`, because it does not know the saved preference. Context the judge needs therefore belongs in the rubric.
- **A rubric worded too broadly:** The first version ("saved preferences take precedence") was also applied by the judge to showing the session state, where it demanded English. It failed in 3 of 3 runs, so not by chance. `user_intent` now explicitly limits the preferences to summaries. Rubrics are test code and need the same care as the agent.
- **Cases shared one user (test setup):** All cases first ran with `user_id: eval_user`. State with the `user:` prefix applies to all sessions of a user, so the preference saved in `praeferenz_speichern` leaked into the other cases running in parallel. Now every case has its own `user_id`, and an offline test checks this.
- **Judge variance:** Single wrong verdicts happen. More samples (`num_samples: 5`) smooth this out. A case that fails once is a hint; one that fails in 3 of 3 runs (`--num_runs 3`) is a finding.

## Next steps

- The easiest way to add cases is to create them from a chat in `adk web` ("From Current Session") and then add the reference answer and rubrics in the JSON file.
- `adk optimize` (slide "ADK Optimize") can automatically improve the agent's instruction based on failed cases.
