"""GitHub access for the workflow — deterministic code, never exposed to the LLMs.

``Gateway`` enforces the rollout mode (``--writes``): every write that is not
permitted goes to the outbox (console + ``outbox.jsonl``) instead of GitHub.
The token lives only in this process; it is not given to the agents or the sandbox.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from SDLC.config import SdlcConfig, Writes
from SDLC.schemas import Comment, IssueData

log = logging.getLogger("sdlc.github")
API = "https://api.github.com"


class GitHubApi:
    """Thin REST client for one repository."""

    def __init__(self, repo: str, token: str | None) -> None:
        self.repo = repo
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "sdlc-agent-team"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.http = httpx.Client(base_url=API, headers=headers, timeout=30)

    def _get(self, path: str, **params) -> list | dict:
        r = self.http.get(f"/repos/{self.repo}{path}", params=params)
        r.raise_for_status()
        return r.json()

    def get_issue(self, number: int) -> IssueData:
        issue = self._get(f"/issues/{number}")
        comments = self._get(f"/issues/{number}/comments", per_page=100)
        events = self._get(f"/issues/{number}/events", per_page=100)
        labeled_by = None
        for ev in events:  # last time agent-ready was set
            if ev.get("event") == "labeled" and (ev.get("label") or {}).get("name") == "agent-ready":
                labeled_by = (ev.get("actor") or {}).get("login")
        return IssueData(
            number=number, title=issue["title"], body=issue.get("body") or "",
            author=(issue.get("user") or {}).get("login", ""),
            labels=[lbl["name"] for lbl in issue.get("labels", [])],
            comments=[Comment(author=(c.get("user") or {}).get("login", ""), body=c.get("body") or "")
                      for c in comments],
            labeled_by=labeled_by,
        )

    def default_branch(self) -> str:
        return self._get("")["default_branch"]

    def comment(self, number: int, body: str) -> None:
        self.http.post(f"/repos/{self.repo}/issues/{number}/comments", json={"body": body}).raise_for_status()

    def set_labels(self, number: int, add: list[str], remove: list[str]) -> None:
        for lbl in remove:
            r = self.http.delete(f"/repos/{self.repo}/issues/{number}/labels/{lbl}")
            if r.status_code not in (200, 404):
                r.raise_for_status()
        if add:
            self.http.post(f"/repos/{self.repo}/issues/{number}/labels", json={"labels": add}).raise_for_status()

    def open_pr(self, head: str, base: str, title: str, body: str) -> str:
        r = self.http.post(f"/repos/{self.repo}/pulls", json={
            "head": head, "base": base, "title": title, "body": body, "draft": False})
        r.raise_for_status()
        pr = r.json()
        self.http.post(f"/repos/{self.repo}/issues/{pr['number']}/labels", json={"labels": ["agent-pr"]})
        return pr["html_url"]

    def ci_status(self, ref: str) -> tuple[str, str]:
        """('pending'|'success'|'failure', summary) of all check runs on *ref*."""
        runs = self._get(f"/commits/{ref}/check-runs", per_page=100).get("check_runs", [])
        if not runs:
            return "pending", "no checks reported yet"
        if any(r["status"] != "completed" for r in runs):
            return "pending", f"{sum(r['status'] != 'completed' for r in runs)} check(s) running"
        bad = [r["name"] for r in runs if r["conclusion"] not in ("success", "neutral", "skipped")]
        return ("failure", "failed: " + ", ".join(bad)) if bad else ("success", f"{len(runs)} check(s) green")


class IssueFile:
    """Reads an issue from a JSON file (examples, tests). Has no write side."""

    def __init__(self, path: Path) -> None:
        self.data = IssueData.model_validate_json(Path(path).read_text(encoding="utf-8"))

    def get_issue(self, number: int) -> IssueData:
        return self.data


class Outbox:
    """Records writes that were not sent to GitHub."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, action: str, **payload) -> None:
        entry = {"time": datetime.now(timezone.utc).isoformat(), "action": action, **payload}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        preview = payload.get("body") or payload
        log.info("[outbox] %s: %s", action, str(preview)[:300].replace("\n", " ⏎ "))


class Gateway:
    """All GitHub side effects of the workflow, gated by the ``--writes`` mode."""

    def __init__(self, cfg: SdlcConfig, reader, api: GitHubApi | None, token: str | None) -> None:
        self.cfg, self.reader, self.api, self.token = cfg, reader, api, token
        self.outbox = Outbox(cfg.workdir / cfg.run_id / "outbox.jsonl")

    def _allowed(self, needed: Writes) -> bool:
        order = [Writes.NONE, Writes.COMMENTS, Writes.ALL]
        return self.api is not None and order.index(self.cfg.writes) >= order.index(needed)

    def get_issue(self) -> IssueData:
        return self.reader.get_issue(self.cfg.issue_number)

    def comment(self, body: str) -> None:
        if self._allowed(Writes.COMMENTS):
            self.api.comment(self.cfg.issue_number, body)
        else:
            self.outbox.record("comment", body=body)

    def set_labels(self, add: list[str], remove: list[str]) -> None:
        if self._allowed(Writes.COMMENTS):
            self.api.set_labels(self.cfg.issue_number, add, remove)
        else:
            self.outbox.record("labels", add=add, remove=remove)

    def push_branch(self, ws) -> None:
        if not (self._allowed(Writes.ALL) and self.token):
            self.outbox.record("push", branch=self.cfg.branch, head=ws.git("rev-parse", "HEAD").strip())
            return
        basic = base64.b64encode(f"x-access-token:{self.token}".encode()).decode()
        remote = f"https://github.com/{self.cfg.repo}.git"
        ws.git("-c", f"http.extraHeader=Authorization: Basic {basic}", "push", "--force-with-lease",
               remote, f"HEAD:refs/heads/{self.cfg.branch}")

    def open_pr(self, title: str, body: str) -> str | None:
        if self._allowed(Writes.ALL):
            return self.api.open_pr(self.cfg.branch, self.cfg.default_branch, title, body)
        self.outbox.record("pull_request", title=title, body=body,
                           head=self.cfg.branch, base=self.cfg.default_branch)
        return None

    def wait_for_ci(self, ref: str, timeout_s: int = 1800, poll_s: int = 30) -> tuple[bool, str]:
        if not self._allowed(Writes.ALL):
            return True, "CI skipped (no PR was opened in this mode)"
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            state, summary = self.api.ci_status(ref)
            if state != "pending":
                return state == "success", summary
            time.sleep(poll_s)
        return False, f"CI did not finish within {timeout_s // 60} minutes"
