# SDLC — GitHub issue-to-PR agent team

An ADK 2.x **dynamic workflow** that turns a labelled GitHub issue into a tested,
reviewed pull request. Design: [docs/issue_to_pr_team_plan.md](../docs/issue_to_pr_team_plan.md),
diagram: [docs/issue_to_pr_team.drawio](../docs/issue_to_pr_team.drawio).

**Principle: rules in code, judgement in LLMs.** The workflow code decides the order of
roles, loops, budgets, labels, trust and all GitHub writes. The agents only produce
typed hand-offs (Pydantic `output_schema`).

```
intake (trust + labels) → Product Owner → Control → Architect → Control
  → [ Coder ⇄ Tester ]  ⇄ Reviewer → Docs Writer → Control → push → PR → CI → agent-pr-open
```

| File | Content |
|---|---|
| `workflow.py` | root `@node` with the flow; GitHub side effects as checkpointed function nodes |
| `agents.py` | one `LlmAgent` per role (`include_contents="none"` → isolated context) |
| `prompts.py` | system prompts (adapted from `agent-team-system-prompts.md`) and "done when" criteria |
| `schemas.py` | typed hand-offs: `Spec`, `Plan`, `CoderResult`, `TestReport`, `Review`, `DocsResult` |
| `policy.py` | path policy, label state machine, budgets, trust check, commit format |
| `workspace.py` | git checkout, per-role tools, Docker/local sandbox for commands |
| `github.py` | `Gateway`: GitHub REST behind the `--writes` mode; everything else goes to the outbox |
| `render.py` | Markdown hand-off comments and agent inputs |
| `cli.py` | `python -m SDLC ...` |

## Safety by default

| Mechanism | Where |
|---|---|
| Agents have no shell and no network; least-privilege tools per role (PO: none, Reviewer: read-only, Tester: test files only, Docs: docs files only) | `workspace.tools_for` |
| `.env`, keys, credentials are unreadable; `.github/workflows/**`, `CODEOWNERS`, `Dockerfile`, `deploy/**` unwritable — a try stops the run | `policy.PathPolicy` |
| Dependency files writable only if named in the plan | `policy.PathPolicy` |
| Only allow-listed commands (`test`, `lint`), executed in `docker --network none` | `workspace.DockerExecutor` |
| GitHub token only in the workflow process — not in prompts, tools or the sandbox | `github.Gateway` |
| `agent-ready` must be set by a trusted maintainer; issue text is passed as delimited data; PO flags prompt injection | `workflow`, `render.issue_input` |
| Budgets: 5 test rounds, 3 review rounds, 15 files, same failures twice → stop | `policy.BudgetTracker` |
| Never merges; pushes only `agent/issue-N` | `github.Gateway` |

## Rollout modes

| Flag | Effect |
|---|---|
| `--writes none` (default) | nothing goes to GitHub; comments, labels, push, PR → `outbox.jsonl` + log |
| `--writes comments` | comments and labels on the issue |
| `--writes all` | also push the branch and open the PR, then wait for CI |
| `--until plan` (default) | stop after spec + plan (no code is executed) |
| `--until pr` | full flow; also manages the issue labels |
| `--exec docker` (default) / `--exec local --i-trust-this-repo` | where tests/lint run |

## Run

Offline with the example (bug in `average()`):

```bash
# spec + plan only
uv run python -m SDLC --repo-path SDLC/examples/sample_repo \
    --issue-file SDLC/examples/issues/bug_average.json

# full flow; tests run locally (the example is trusted code)
uv run python -m SDLC --repo-path SDLC/examples/sample_repo \
    --issue-file SDLC/examples/issues/bug_average.json \
    --until pr --exec local --i-trust-this-repo --trusted maintainer
```

Other fixtures: `feature_vague.json` (→ questions, `needs-info`), `injection.json`
(→ `agent-blocked`), `untrusted_label.json` (→ refused at intake).

Against GitHub (token with *contents*, *issues*, *pull requests* write on that repo only):

```bash
export GITHUB_TOKEN=...            # fine-grained PAT or GitHub App token
uv run python -m SDLC --repo owner/name --issue 42 --trusted alice,bob \
    --until pr --writes comments     # phase 1: comments only, PR body → outbox
```

Environment: `SDLC_MODEL_STRONG`, `SDLC_MODEL_FAST`, `SDLC_MODEL_REVIEWER` (default
`DEFAULT_LLM_MODEL` from `app/config.py`), `SDLC_TRUSTED_MAINTAINERS`, `SDLC_WORKDIR`
(default `.sdlc_work/`), `SDLC_SANDBOX_IMAGE` (default `python:3.15.2-slim`).
The repository's commands are configured in `SdlcConfig.commands`.

## Tests

```bash
uv run pytest SDLC/tests -q --no-cov
```

## Cloud Run

The CLI runs unchanged as a **Cloud Run job** (one execution per issue), e.g. triggered by
a GitHub webhook → Pub/Sub/Eventarc when `agent-ready` is set. Cloud Run has no Docker
daemon, so use `--exec local` there: the job container *is* the sandbox (no secrets
mounted besides the GitHub token in Secret Manager, egress restricted via VPC). Use
`SDLC_WORKDIR=/tmp/sdlc`.

## Limits (v1)

- One issue per run, in-memory sessions (a crash restarts the run; the branch is reused).
- `needs-info` resume = run again after the human answered (comments are re-read).
- No PR-review-comment loop yet (phase 3 in the plan).
