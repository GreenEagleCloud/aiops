"""Run configuration for the SDLC issue-to-PR team.

Values come from CLI arguments (see ``SDLC/cli.py``) with environment fallbacks.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from app import config as app_config


class Writes(str, Enum):
    """What the team may write to GitHub (rollout phases, see docs/issue_to_pr_team_plan.md)."""

    NONE = "none"          # phase 0: nothing, every write goes to the outbox log
    COMMENTS = "comments"  # phase 1: comments and labels only
    ALL = "all"            # phase 2+: also push branch agent/* and open the PR


class Until(str, Enum):
    """How far the workflow runs."""

    PLAN = "plan"  # intake → spec → plan, then stop (no code is written or executed)
    PR = "pr"      # full flow: code, tests, review, docs, PR


class ExecBackend(str, Enum):
    DOCKER = "docker"  # build/lint/test run in a throw-away container without network
    LOCAL = "local"    # run on this machine — only for repositories you trust


@dataclass
class Budgets:
    max_iterations: int = 5       # Coder ⇄ Tester rounds
    max_review_rounds: int = 3    # Reviewer ⇄ Coder rounds
    max_files_changed: int = 15   # per pull request
    command_timeout_s: int = 600  # per build/lint/test command


@dataclass
class SdlcConfig:
    repo: str                                   # "owner/name" (or "local/<name>" for --repo-path)
    issue_number: int
    default_branch: str = "main"
    trusted_maintainers: list[str] = field(default_factory=list)
    writes: Writes = Writes.NONE
    until: Until = Until.PLAN
    exec_backend: ExecBackend = ExecBackend.DOCKER
    budgets: Budgets = field(default_factory=Budgets)
    workdir: Path = Path(os.getenv("SDLC_WORKDIR", ".sdlc_work"))
    # Allow-listed commands; the agents can only run these (no free shell).
    commands: dict[str, list[str]] = field(default_factory=lambda: {
        "test": ["python", "-m", "pytest", "-q"],
        "lint": ["python", "-m", "compileall", "-q", "."],
    })
    sandbox_image: str = os.getenv("SDLC_SANDBOX_IMAGE", "python:3.15.2-slim")
    # Models per role: strong model for reasoning-heavy roles, flash for the rest.
    model_strong: str = os.getenv("SDLC_MODEL_STRONG", app_config.DEFAULT_LLM_MODEL)
    model_fast: str = os.getenv("SDLC_MODEL_FAST", app_config.DEFAULT_LLM_MODEL)
    # Reviewer should differ from the Coder if possible (independent judgement).
    model_reviewer: str = os.getenv("SDLC_MODEL_REVIEWER", app_config.DEFAULT_LLM_MODEL)

    @property
    def branch(self) -> str:
        return f"agent/issue-{self.issue_number}"

    @property
    def run_id(self) -> str:
        return f"{self.repo.replace('/', '__')}__{self.issue_number}"
