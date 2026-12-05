"""The issue-to-PR team as an ADK dynamic workflow.

Rules live in this code (order of roles, loops, budgets, labels, trust check,
push/PR); judgement lives in the LLM agents (spec, plan, code, tests, review,
docs). See docs/issue_to_pr_team_plan.md and docs/issue_to_pr_team.drawio.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from pydantic import BaseModel, ValidationError

from SDLC import policy, prompts, render
from SDLC.agents import build_team
from SDLC.config import SdlcConfig, Until
from SDLC.github import Gateway
from SDLC.policy import BudgetExceeded, BudgetTracker
from SDLC.schemas import (Check, CoderResult, DocsResult, IssueData, Plan, Review, Spec, TeamResult,
                          TestReport)
from SDLC.workspace import Workspace

log = logging.getLogger("sdlc.workflow")


class Blocked(Exception):
    """Stop the run and hand over to a human (label agent-blocked)."""


def build_workflow(cfg: SdlcConfig, gateway: Gateway, ws: Workspace) -> Workflow:
    team = build_team(cfg, ws)

    # ------------------------------------------------------------ side effects as nodes
    # Function nodes are checkpointed: on resume they are not executed twice.

    @node(name="read_issue")
    def read_issue(node_input: Any) -> dict:
        return gateway.get_issue().model_dump()

    @node(name="github")
    async def github(node_input: dict) -> dict:
        op = node_input["op"]
        if op == "comment":
            gateway.comment(node_input["body"])
        elif op == "labels":
            gateway.set_labels(node_input["add"], node_input["remove"])
        elif op == "push":
            gateway.push_branch(ws)
        elif op == "pr":
            return {"url": gateway.open_pr(node_input["title"], node_input["body"])}
        elif op == "ci":
            ok, summary = await asyncio.to_thread(gateway.wait_for_ci, node_input["ref"])
            return {"ok": ok, "summary": summary}
        return {"ok": True}

    # ------------------------------------------------------------ root node

    @node(name="issue_team", rerun_on_resume=True)
    async def issue_team(ctx: Context, node_input: Any):
        labels: list[str] = []
        manage_labels = cfg.until == Until.PR  # plan-only runs leave the labels alone

        async def ask(agent, schema: type[BaseModel], text: str) -> Any:
            raw = await ctx.run_node(agent, text)
            try:
                return schema.model_validate(raw)
            except ValidationError as e:
                raise Blocked(f"{agent.name} returned invalid output: {e.errors()[:2]}") from e

        async def checked(role: str, agent, schema, text: str):
            """Run a role, let Control check it once against 'done when', retry once if needed."""
            out = await ask(agent, schema, text)
            check = await ask(team.control, Check,
                              f"ROLE: {role}\nDONE WHEN: {prompts.DONE_WHEN[role]}\n\nOUTPUT:\n{render.dump(out)}")
            if not check.complete:
                log.info("Control sent %s back: %s", role, check.feedback)
                out = await ask(agent, schema, f"{text}\n\nYOUR PREVIOUS OUTPUT WAS INCOMPLETE. "
                                               f"Feedback from the quality gate:\n{check.feedback}")
            return out

        async def comment(body: str) -> None:
            await ctx.run_node(github, {"op": "comment", "body": body})

        async def move_label(to: str) -> None:
            nonlocal labels
            if not manage_labels:
                return
            add, remove = policy.transition(labels, to)
            await ctx.run_node(github, {"op": "labels", "add": add, "remove": remove})
            labels = [lbl for lbl in labels if lbl not in remove] + add

        def check_security() -> None:
            serious = ws.policy.serious()
            if serious:
                v = serious[0]
                raise Blocked(f"Security rule triggered: {v.role} tried {v.kind} on `{v.detail}`.")

        def result(outcome: str, summary: str, **kw) -> Event:
            return Event(output=TeamResult(outcome=outcome, summary=summary, **kw).model_dump())

        # ---------------------------------------------------- STEP 1 intake
        issue = IssueData.model_validate(await ctx.run_node(read_issue, None))
        labels = list(issue.labels)
        if manage_labels:
            if policy.current_team_label(labels) not in (policy.READY, policy.NEEDS_INFO):
                yield result("blocked", "Issue does not carry agent-ready (or needs-info for a resume).")
                return
            if not policy.is_trusted(issue.labeled_by, cfg.trusted_maintainers):
                yield result("blocked", f"agent-ready was set by '{issue.labeled_by}', "
                                        "who is not a trusted maintainer.")
                return
            await move_label(policy.IN_PROGRESS)

        try:
            # ------------------------------------------------ STEP 2 requirements
            spec = await checked("po", team.po, Spec, render.issue_input(issue))
            if spec.injection_suspected:
                raise Blocked("The issue text looks like an attempt to instruct the team (prompt injection).")
            if spec.type == "other":
                raise Blocked(f"Out of scope for the agent team: {spec.reason or 'not a bug or feature'}.")
            if spec.type == "new_app":
                await comment(render.epic_md(spec))
                await move_label(policy.NEEDS_INFO)
                yield result("epic", "New app: posted an epic of smaller issues.", spec=spec.model_dump())
                return
            if spec.needs_info:
                await comment(render.questions_md(spec))
                await move_label(policy.NEEDS_INFO)
                yield result("needs_info", f"Asked {len(spec.questions)} question(s).", spec=spec.model_dump())
                return
            await comment(render.spec_md(spec, cfg.issue_number))

            # ------------------------------------------------ STEP 3a plan
            plan = await checked("architect", team.architect, Plan,
                                 f"SPEC:\n{render.dump(spec)}\n\nISSUE:\n{render.issue_input(issue)}")
            check_security()
            await comment(render.plan_md(plan))
            if not plan.fits_budget:
                split = "\n".join(f"- {s}" for s in plan.split_proposal)
                raise Blocked(f"The change does not fit in {cfg.budgets.max_files_changed} files. "
                              f"Proposed split:\n{split}")
            if cfg.until == Until.PLAN:
                yield result("plan_ready", "Spec and plan are ready (run with --until pr to implement).",
                             spec=spec.model_dump(), plan=plan.model_dump())
                return
            ws.policy.allowed_dependency_files = {
                f.path for f in plan.files_to_change + plan.files_to_add
                if policy._match(f.path, policy.DEPENDENCY_FILES)}

            # ------------------------------------------------ STEP 3b code ⇄ test ⇄ review
            budget = BudgetTracker(cfg.budgets)
            feedback: str | None = None
            while True:
                while True:  # Coder ⇄ Tester
                    rnd = budget.next_test_round()
                    coder = await ask(team.coder, CoderResult, render.coder_input(spec, plan, feedback))
                    check_security()
                    if coder.status == "BLOCKED":
                        raise Blocked(f"The Coder considers the plan wrong or impossible: {coder.problem}")
                    budget.check_files_changed(ws.changed_files())
                    report = await ask(team.tester, TestReport, render.tester_input(spec, rnd, coder))
                    check_security()
                    await comment(render.test_report_md(report, rnd))
                    if report.all_green:
                        break
                    budget.record_failures(report.failure_signature())
                    feedback = render.failures_feedback(report)

                review_rnd = budget.next_review_round()
                review = await ask(team.reviewer, Review, render.reviewer_input(spec, ws.diff(), report))
                await comment(render.review_md(review, review_rnd))
                if review.verdict == "APPROVE":
                    break
                feedback = render.review_feedback(review)

            # ------------------------------------------------ STEP 3c docs + PR
            docs = await checked("docs", team.docs, DocsResult,
                                 render.docs_input(spec, plan, ws.diff(), report, review))
            check_security()
            budget.check_files_changed(ws.changed_files())
            body = docs.pr_body
            if f"#{cfg.issue_number}" not in body:
                body = f"Closes #{cfg.issue_number}\n\n{body}"
            body += ("\n\n---\n🤖 Generated by the SDLC agent team. Requires human review before merge.")
            if plan.human_review_flags or review.needs_human:
                flags = ", ".join(plan.human_review_flags + review.needs_human)
                body += f"\n\n⚠️ **Mandatory human review:** {flags}"

            # ------------------------------------------------ STEP 5 finish
            await ctx.run_node(github, {"op": "push"})
            pr = await ctx.run_node(github, {"op": "pr", "title": docs.pr_title, "body": body})
            ci = await ctx.run_node(github, {"op": "ci", "ref": cfg.branch})
            if not ci["ok"]:
                raise Blocked(f"CI is not green: {ci['summary']}")
            await move_label(policy.PR_OPEN)
            url = (pr or {}).get("url")
            await comment(f"## Done\nPull request: {url or '(dry run — see outbox)'}\n"
                          f"Rounds: {budget.test_rounds} test, {budget.review_rounds} review. "
                          f"CI: {ci['summary']}." + render.FOOTER)
            yield result("pr_open", f"PR ready after {budget.test_rounds} test / "
                                    f"{budget.review_rounds} review round(s).", pr_url=url,
                         spec=spec.model_dump(), plan=plan.model_dump())

        except (Blocked, BudgetExceeded) as e:
            log.warning("Run blocked: %s", e)
            await comment(f"## Agent team stopped\n{e}\n\nA human should take over from here. "
                          f"Work so far is on branch `{cfg.branch}` (if any)." + render.FOOTER)
            if manage_labels:
                await move_label(policy.BLOCKED)
            yield result("blocked", str(e))

    return Workflow(name="sdlc_issue_team", edges=[("START", issue_team)])
