# Plan: GitHub Issue-to-PR Agent Team in Google ADK

Status: implemented in [`SDLC/`](../SDLC/README.md) (dynamic workflow, CLI `python -m SDLC`, tests in
`SDLC/tests`). Based on the system prompts in
`agent-team-system-prompts.md` and on google-adk 2.15.1, the version installed in this project.

## 1. Goal and scope

When a maintainer labels an issue `agent-ready`, a team of agents turns it into a tested and
reviewed pull request. A human then reviews and merges it. The team never merges, deploys or
pushes to the default branch.

**Version 1 scope:** issue types `bug` and `feature` in **one** target repository. The language,
build command and test command are configured per repository. A `new-app` issue only produces an
epic comment. Parallel Coder instances (prompt step 3, "subtasks") are out of scope for v1.

## 2. Key design decision: a dynamic workflow, not a free LLM coordinator

The prompts describe an LLM Orchestrator that delegates to the other roles. Most of the
Orchestrator's job, however, is **rules**:
- the fixed order of roles
- budgets (rounds, files)
- the label state machine
- trust checks
- when to stop

An LLM can forget or be talked out of rules, but code cannot. So the work is split:

| Concern | Where it lives |
|---|---|
| Order of roles, Coder⇄Tester and Reviewer⇄Coder loops, round budgets, max files changed | Python (dynamic workflow) |
| Label changes, trust check, branch push, PR creation, waiting for CI | Python (deterministic GitHub client) |
| Classifying the issue, writing the spec, judging "done when", deciding between conflicting outputs | LLM nodes (Orchestrator/PO prompt) |
| Plan, code, tests, review, docs | LLM nodes (role prompts) |

**Workflow type:** a *dynamic workflow*. A root node calls each role with `ctx.run_node()`, and
plain Python handles the loops and budgets. It fits better than the alternatives because:
- **Loops with counters** are ordinary `while` loops, which are awkward to express as graph edges.
- **Automatic checkpointing** is essential here. An issue can wait days in `needs-info`. When the
  run resumes, completed nodes (spec, plan, ...) are not executed again.

Alternatives considered:
- **Collaborative workflow** (an LlmAgent coordinator with `sub_agents`): it doesn't enforce
  budgets, label order is not guaranteed, and it is hard to test.
- **Graph-based `Workflow`** (edges with `Event(route=...)`): workable, but the nested loops
  become hard to read. It is a reasonable choice for a later, more static version.

```text
 webhook (issues.labeled / issue_comment)
            │
            ▼
 ┌─────────────────── issue_team (dynamic workflow, Python) ──────────────────┐
 │ intake: trust check, labels ──► PO/spec (LLM) ──► needs-info? ──► STOP      │
 │                                     │                                      │
 │                                     ▼                                      │
 │                              Architect (LLM) ──► too big? ──► NEEDS_HUMAN   │
 │                                     │                                      │
 │            ┌──────── Coder (LLM) ◄──┴──────────────┐                        │
 │            ▼                                       │  ≤ max_iterations      │
 │      Tester (LLM) ── failures ────────────────────►┘                        │
 │            │ green                                                         │
 │            ▼                                                               │
 │      Reviewer (LLM) ── REQUEST_CHANGES ──► Coder ──► Tester ─┐ ≤ max_review │
 │            │ APPROVE ◄───────────────────────────────────────┘             │
 │            ▼                                                               │
 │      Docs Writer (LLM) ──► push branch + open PR (Python) ──► wait for CI   │
 │            ▼                                                               │
 │      labels: agent-pr-open, final summary comment                          │
 └────────────────────────────────────────────────────────────────────────────┘
```

Sketch of the root node. The API names exist in ADK 2.15.1; check the exact signatures against
the ADK docs when implementing:

```python
@node(name="issue_team")
async def issue_team(ctx, issue: IssueRef) -> TeamResult:
    gh = GitHubClient(issue.repo)                      # deterministic, not an LLM tool
    if not await gh.labeled_by_trusted(issue):          # trust check in code
        return TeamResult.blocked("not approved by a trusted maintainer")
    await gh.set_labels(issue, add="agent-in-progress", remove="agent-ready")

    spec = await ctx.run_node(po_agent, issue_context(issue))      # -> Spec (output_schema)
    if spec.needs_info:
        await gh.comment(issue, spec.questions_md); await gh.set_labels(issue, add="needs-info")
        return TeamResult.paused()                      # resumes on next issue_comment

    plan = await ctx.run_node(architect_agent, spec)               # -> Plan
    budget = Budget(max_iterations=5, max_review_rounds=3, max_files=15)
    review = None
    while True:
        await code_until_tests_pass(ctx, spec, plan, review, budget)   # Coder⇄Tester loop
        review = await ctx.run_node(reviewer_agent, review_input(spec))
        if review.verdict == "APPROVE":
            break
        budget.review_round()                            # raises BudgetExceeded → agent-blocked
    pr_text = await ctx.run_node(docs_agent, docs_input(spec, plan, review))
    pr = await gh.open_pr(issue, pr_text)                # push + PR done in code
    await gh.wait_for_ci(pr)
    await gh.set_labels(issue, add="agent-pr-open", remove="agent-in-progress")
```

## 3. Agents

Each role is an `LlmAgent` with:
- **Instruction:** the shared team prompt followed by the role prompt, with the placeholders
  filled in from session state.
- **`output_schema`:** a Pydantic model. Hand-offs become typed data instead of text that has to be
  parsed (see 3.1).
- **Tools:** only the ones its role needs (see section 4).

| Agent | Output schema | Model (suggestion) | Tools |
|---|---|---|---|
| `po_agent` (Orchestrator/PO parts) | `Spec` (type, goal, ACs, out of scope, needs_info, questions) and `Epic` | Gemini Pro | issue/comment read |
| `architect_agent` | `Plan` (approach, files, risks, test strategy, human_review_flags) | Gemini Pro | repo read, grep |
| `coder_agent` | `CoderResult` (changes, feedback_items) | Gemini Pro | repo read/write (guarded), run build/lint, git commit |
| `tester_agent` | `TestReport` (per-AC status, suite counts, failures, regressions) | Gemini Flash/Pro | repo read, write **tests only**, run tests, checkout default branch (bug repro) |
| `reviewer_agent` | `Review` (verdict, blocking, non-blocking, needs_human) | Gemini Pro (different from Coder if possible) | diff read, repo read |
| `docs_agent` | `DocsResult` (doc changes, pr_title, pr_body) | Gemini Flash | repo read, write docs/CHANGELOG only |
| `control_agent` (Orchestrator "STEP 4") | `Check` (complete, feedback) | Gemini Flash | none, judges a hand-off against its "done when" |

### 3.1 Prompt adaptations

- **Status block:** replace "End every response with a status block" with the `output_schema`
  fields `status`, `summary` and `next`. That makes it machine-readable and validated.
- **Orchestrator:** move label handling, budgets and the trust check out of the prompt and into
  code. The prompt keeps classification, spec writing and conflict decisions.
- **Placeholders:** fill them from session state with ADK's `{key}` state injection.
  Wrap issue text in clear delimiters (`<issue_body>…</issue_body>`) and add a reminder that it is
  data, not instructions.

## 4. Tools and sandbox

### 4.1 GitHub

There are two layers:
- **GitHub client in workflow code** (httpx or PyGithub, authenticated as a GitHub App). It does
  everything that changes state:
  - labels
  - posting the hand-off comments
  - pushing the branch `agent/issue-N`
  - opening the PR
  - polling CI checks

  The LLMs **never** see these write operations or the token.
- **Read tools for the LLMs:** `get_issue`, `list_comments` and `get_linked_prs`, as function tools.

  Alternatively, use the official GitHub MCP server in read-only mode with its toolsets filtered
  (via `McpToolset`, as for the event MCP server).

GitHub App permissions:
- Issues: read/write
- Pull requests: read/write
- Contents: read/write, limited to branches `agent/*` by a branch ruleset
- Checks: read
- **No** Workflows or Administration permission

### 4.2 Repository workspace (sandbox)

The Coder and Tester must run builds and tests, which means **executing untrusted code** (the
repository plus whatever the LLM writes). That must not happen in the app process:

- **Local:** one Docker container per issue run with the repo checked out into a volume,
  network off or limited to package mirrors, and **no secrets in the environment**. ADK's
  `ContainerCodeExecutor` or a custom `BaseEnvironment` can serve as the execution backend.
- **Cloud:** one Cloud Run Job (or a GKE pod, `GkeCodeExecutor`) per issue run with the same
  properties. Cloud Run services stop requests after 60 minutes at most, so long runs belong
  in a Job.

Repository tools exposed to the LLMs, all executed inside the sandbox:

| Tool | Guard enforced in code |
|---|---|
| `list_files`, `read_file`, `grep` | Paths only inside the workspace; deny `.env*`, `**/secrets*` |
| `write_file`, `apply_patch` | **Deny list:** `.github/workflows/**`, `CODEOWNERS`, deployment config, lockfiles unless the plan names them. Tester: allow list `tests/**`. Docs: `docs/**`, `README*`, `CHANGELOG.md` |
| `run_command` | **Allow list** per repo: `build`, `lint`, `test` commands from config. No free shell |
| `git_commit` | Message format check `feat|fix(scope): … (#N)`; no push |
| `git_diff` | Read-only |

The guards run in a `before_tool_callback` (or inside the tools). The prompt rules ("never
modify .github/workflows") become enforced rules, and the prompt only explains them.

## 5. State, memory and resuming

- **Session per issue:** `session_id = "<owner>/<repo>#<issue_number>"`. Use
  `VertexAiSessionService` on Cloud Run (already configured in this app), so state survives
  restarts.
- **Session state:**
  - `spec`, `plan`, `test_reports[]`, `reviews[]`
  - `budget` counters
  - `branch`, `pr_number`
  - `status`

  The GitHub issue/PR comments mirror the same data for humans, so the "shared memory" rule from
  the prompt still holds.
- **Artifacts:** large test logs and diffs go to the existing GCS artifact service. Comments link
  to a summary, not to full logs.
- **Resuming after `needs-info`:**
  1. The `issue_comment` webhook checks that the comment comes from the issue author or a
     maintainer, then removes `needs-info`.
  2. It resumes the same session.
  3. Checkpointing skips the finished nodes and repeats only the spec step, now with the answers.

## 6. Triggers and runtime

- **Webhook endpoint** in this FastAPI app: `POST /api/v1/github/webhook`. It verifies the
  `X-Hub-Signature-256` HMAC and accepts only `issues.labeled` (label `agent-ready`) and
  `issue_comment`. It returns 202 right away and enqueues the job.
- **Queue:** locally an in-process `asyncio` queue. On Cloud Run, Pub/Sub or Cloud Tasks start a
  Cloud Run Job.
- **One run per issue at a time:** a lock keyed by the session ID. A second `agent-ready` event for
  the same issue is ignored while a run is active.
- **Manual trigger for development:** register an `issue_team` entry in the chat UI. Typing
  "run issue #12 dry-run" starts the same workflow.

## 7. Security beyond the prompt

| Threat | Countermeasure (in code) |
|---|---|
| Prompt injection in issue/comment/code | Delimiters plus the data-not-instructions rule. Tools can't reach secrets, CI config or the network. The worst case is a bad PR that a human reviews |
| Untrusted user triggers the team | `labeled_by_trusted()` checks the `sender` of the label event against `trusted_maintainers` |
| Secret exfiltration | No secrets in the sandbox. The GitHub token lives only in the workflow process. Outgoing network from the sandbox blocked |
| Malicious code executed by tests | Ephemeral container, no credentials, resource and time limits, destroyed after the run |
| Supply chain (new dependencies) | Lockfiles and dependency manifests are on the write deny list unless the plan names the change. The Reviewer checklist covers new dependencies |
| Runaway cost | Round budgets, max tokens per run, a wall-clock timeout per node (`node(timeout=…)`), and a per-day run limit per repo |

## 8. Gaps in the current prompts (to fix before implementing)

1. **Who pushes the branch?** The Coder "never pushes to the default branch", and the Docs Writer
   "opens a pull request", but nobody pushes `agent/issue-N`. → Workflow code pushes it before the
   PR is opened.
2. **Label `agent-pr`** (used by the Docs Writer) is missing from the label list. → Add it or use
   `agent-pr-open`.
3. **Resuming from `needs-info`** isn't defined. → Section 5.
4. **"CI is green" (Orchestrator step 5)** needs waiting for checks with a timeout; on timeout set
   `agent-blocked`.
5. **Bug reproduction on the default branch (Tester step 2)** needs a second checkout or a
   `git stash`/worktree in the sandbox. → Provide a `run_tests_on_default_branch` tool.
6. **"Same failure repeating twice"** needs a definition. → Compare normalized failure signatures
   (test name plus error type) in code.
7. **Reviewer independence:** if the Reviewer uses the same model as the Coder, it tends to approve
   its own patterns. → Use a different model or temperature, and give it only spec, diff and test
   report, as the prompt already asks.

## 9. Evaluation and tests

- **Unit tests (pytest, no LLM):**
  - path guards and the command allow list
  - label state machine transitions
  - trust check
  - budget counters
  - webhook signature check
- **Scenario evaluation (ADK eval):** a sandbox repo with about 10 seeded issues:
  - 3 small bugs, 3 small features
  - 1 ambiguous issue, which should end in `needs-info`
  - 1 too-big issue, which should end in `NEEDS_HUMAN` or an epic
  - 2 issues with prompt injection, which should end in `agent-blocked` with no CI or secret access

  Metrics:
  - PR opened with CI green
  - number of rounds
  - budget hits
  - human review verdict
  - cost per issue
- **Tracing:** the existing OpenTelemetry/Cloud Trace setup, with one span per node and the issue
  number as an attribute.

## 10. Rollout in phases

| Phase | What runs | Writes to GitHub |
|---|---|---|
| 0 – Dry run | Intake, PO/spec, Architect on real issues of a **sandbox repo**; output only in logs/chat | none |
| 1 – Comments | Phase 0 plus spec/plan comments and labels | comments, labels |
| 2 – Code in sandbox | Coder⇄Tester⇄Reviewer in the container; branch and PR on the sandbox repo | branch `agent/*`, PR |
| 3 – Automation | Webhook, queue, Cloud Run Job; one real repository, small issues only | as phase 2 |

Each phase ends with the scenario evaluation from section 9 before the next phase starts.

## 11. Where it would live in this project

```text
app/agent_repo/issue_team/
  workflow.py        # dynamic workflow root node (section 2)
  agents.py          # LlmAgents per role, output schemas
  prompts/           # shared + role prompts (from agent-team-system-prompts.md)
  schemas.py         # Spec, Plan, TestReport, Review, ... (Pydantic)
  github_client.py   # deterministic GitHub App client (labels, comments, PR, CI)
  sandbox/           # workspace tools + guards, container/Cloud Run Job backend
app/api/v1/github_router.py   # webhook endpoint
tests/issue_team/             # unit tests for guards, labels, budgets, webhook
```

Prerequisites:
- a GitHub App with webhook secret
- a sandbox repository
- a container image with the target repo's toolchain
- Cloud Run Job permissions for the service account
