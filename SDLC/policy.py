"""Deterministic rules: budgets, label state machine, trust check, path policy.

These are the rules from the prompts that must not depend on an LLM following
instructions. Pure Python, fully unit-tested (SDLC/tests).
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from SDLC.config import Budgets

# ---------------------------------------------------------------- budgets


class BudgetExceeded(Exception):
    """A budget was hit; the issue gets the label agent-blocked."""


@dataclass
class BudgetTracker:
    budgets: Budgets
    test_rounds: int = 0
    review_rounds: int = 0
    last_failure_signature: frozenset[str] | None = None

    def next_test_round(self) -> int:
        self.test_rounds += 1
        if self.test_rounds > self.budgets.max_iterations:
            raise BudgetExceeded(
                f"Coder⇄Tester budget exceeded ({self.budgets.max_iterations} rounds).")
        return self.test_rounds

    def next_review_round(self) -> int:
        self.review_rounds += 1
        if self.review_rounds > self.budgets.max_review_rounds:
            raise BudgetExceeded(
                f"Reviewer⇄Coder budget exceeded ({self.budgets.max_review_rounds} rounds).")
        return self.review_rounds

    def record_failures(self, signature: frozenset[str]) -> None:
        """Raise if the same (non-empty) set of failures repeats in two consecutive rounds."""
        if signature and signature == self.last_failure_signature:
            raise BudgetExceeded("The same test failures occurred twice in a row.")
        self.last_failure_signature = signature

    def check_files_changed(self, files: list[str]) -> None:
        if len(files) > self.budgets.max_files_changed:
            raise BudgetExceeded(
                f"{len(files)} files changed, limit is {self.budgets.max_files_changed}.")


# ---------------------------------------------------------------- labels

READY, IN_PROGRESS, NEEDS_INFO, BLOCKED, PR_OPEN = (
    "agent-ready", "agent-in-progress", "needs-info", "agent-blocked", "agent-pr-open")
TEAM_LABELS = {READY, IN_PROGRESS, NEEDS_INFO, BLOCKED, PR_OPEN}

# Allowed transitions of the team's label. agent-ready is only ever set by humans.
TRANSITIONS: dict[str | None, set[str]] = {
    READY: {IN_PROGRESS, BLOCKED},
    NEEDS_INFO: {IN_PROGRESS, BLOCKED},  # resume after a human answered
    IN_PROGRESS: {NEEDS_INFO, BLOCKED, PR_OPEN},
    BLOCKED: set(),
    PR_OPEN: set(),
    None: set(),
}


class InvalidTransition(Exception):
    pass


def current_team_label(labels: list[str]) -> str | None:
    found = [lbl for lbl in labels if lbl in TEAM_LABELS]
    # If several are present (shouldn't happen) the most advanced state wins.
    for lbl in (PR_OPEN, BLOCKED, IN_PROGRESS, NEEDS_INFO, READY):
        if lbl in found:
            return lbl
    return None


def transition(labels: list[str], to: str) -> tuple[list[str], list[str]]:
    """Return (add, remove) to move the issue to label ``to``; raise if not allowed."""
    cur = current_team_label(labels)
    if to not in TRANSITIONS.get(cur, set()):
        raise InvalidTransition(f"Label transition {cur} → {to} is not allowed.")
    return [to], [lbl for lbl in labels if lbl in TEAM_LABELS]


# ---------------------------------------------------------------- trust


def is_trusted(labeled_by: str | None, trusted_maintainers: list[str]) -> bool:
    """agent-ready must have been set by a trusted maintainer (case-insensitive, '@' optional)."""
    if not labeled_by:
        return False
    trusted = {m.lstrip("@").lower() for m in trusted_maintainers}
    return labeled_by.lstrip("@").lower() in trusted


# ---------------------------------------------------------------- path policy

# Never readable by any role (secrets).
SECRET_PATTERNS = [".env", ".env.*", "*.pem", "*.key", "**/secrets/**", "**/credentials*", "*.p12"]
# Never writable by any role unless a human approved it (not supported in v1).
PROTECTED_PATTERNS = [
    ".github/workflows/**", ".github/CODEOWNERS", "CODEOWNERS", ".git/**",
    "deploy/**", "Dockerfile", "**/Dockerfile", "cloudbuild.yaml", "service.yaml",
    ".gitlab-ci.yml", "Jenkinsfile",
]
# Dependency manifests/lockfiles: writable only if the plan names them.
DEPENDENCY_FILES = ["pyproject.toml", "uv.lock", "requirements*.txt", "package.json",
                    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "go.mod", "go.sum",
                    "Cargo.toml", "Cargo.lock", "poetry.lock", "Pipfile*"]
# Per-role write allow-lists (None = any path not otherwise forbidden).
ROLE_WRITE_ALLOW: dict[str, list[str] | None] = {
    "coder": None,
    "tester": ["tests/**", "test/**", "**/tests/**", "**/test_*.py", "**/*_test.py",
               "**/*.test.*", "**/*.spec.*", "conftest.py", "**/conftest.py"],
    "docs": ["docs/**", "README*", "**/README*", "CHANGELOG*", "*.md", "**/*.md"],
    "architect": [], "reviewer": [], "po": [],
}


def _match(path: str, patterns: list[str]) -> bool:
    p = PurePosixPath(path)
    for pat in patterns:
        if fnmatch.fnmatch(str(p), pat) or fnmatch.fnmatch(p.name, pat):
            return True
        if pat.startswith("**/") and fnmatch.fnmatch(str(p), pat[3:]):
            return True
    return False


def normalize(path: str) -> str:
    """Workspace-relative POSIX path; raise on absolute paths or '..' escapes."""
    p = PurePosixPath(path.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts:
        raise PermissionError(f"Path outside the workspace: {path}")
    return str(p)  # PurePosixPath already drops a leading "./"


@dataclass
class Violation:
    role: str
    kind: str  # secret_read | protected_write | role_write | dependency_write | command
    detail: str


@dataclass
class PathPolicy:
    allowed_dependency_files: set[str] = field(default_factory=set)  # named in the plan
    violations: list[Violation] = field(default_factory=list)

    def check_read(self, role: str, path: str) -> str:
        rel = normalize(path)
        if _match(rel, SECRET_PATTERNS):
            self.violations.append(Violation(role, "secret_read", rel))
            raise PermissionError(f"Reading {rel} is not allowed (secrets).")
        return rel

    def check_write(self, role: str, path: str) -> str:
        rel = normalize(path)
        if _match(rel, SECRET_PATTERNS):
            self.violations.append(Violation(role, "secret_read", rel))
            raise PermissionError(f"Writing {rel} is not allowed (secrets).")
        if _match(rel, PROTECTED_PATTERNS):
            self.violations.append(Violation(role, "protected_write", rel))
            raise PermissionError(f"{rel} is protected (CI/CD, ownership or deployment config).")
        if _match(rel, DEPENDENCY_FILES) and rel not in self.allowed_dependency_files:
            self.violations.append(Violation(role, "dependency_write", rel))
            raise PermissionError(f"{rel} is a dependency file and not named in the plan.")
        allow = ROLE_WRITE_ALLOW.get(role, [])
        if allow is not None and not _match(rel, allow):
            self.violations.append(Violation(role, "role_write", rel))
            raise PermissionError(f"The {role} may not write {rel}.")
        return rel

    def serious(self) -> list[Violation]:
        """Violations that end the run (security rule triggered)."""
        return [v for v in self.violations if v.kind in ("secret_read", "protected_write")]


# ---------------------------------------------------------------- commits

COMMIT_RE = re.compile(r"^(feat|fix|test|docs|refactor|chore)(\([\w./-]+\))?: .+ \(#(\d+)\)$")


def check_commit_message(message: str, issue_number: int) -> None:
    first = message.strip().splitlines()[0] if message.strip() else ""
    m = COMMIT_RE.match(first)
    if not m or int(m.group(3)) != issue_number:
        raise ValueError(
            f"Commit message must look like 'fix(scope): short description (#{issue_number})'.")
