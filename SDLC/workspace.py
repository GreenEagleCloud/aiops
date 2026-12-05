"""Repository workspace, execution sandbox and the guarded tools per role.

- Git operations run on the host with hooks disabled (no repository code runs).
- Build/lint/test commands execute repository code and therefore run through an
  ``Executor``: a throw-away Docker container without network (default) or, only
  for trusted repositories, a local subprocess with a scrubbed environment.
- Every tool checks the ``PathPolicy`` before touching a file. Tools return
  "ERROR: ..." strings instead of raising, so the agent can adapt.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from SDLC.config import ExecBackend, SdlcConfig
from SDLC.policy import ROLE_WRITE_ALLOW, PathPolicy, Violation, _match, check_commit_message

MAX_OUTPUT = 8000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
             "dist", "build", ".tox"}


def _tail(text: str, limit: int = MAX_OUTPUT) -> str:
    return text if len(text) <= limit else f"... ({len(text) - limit} chars cut)\n" + text[-limit:]


# ---------------------------------------------------------------- executors


class Executor:
    def run(self, cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
        raise NotImplementedError


class LocalExecutor(Executor):
    """Runs commands on this machine. Only for repositories you trust."""

    def run(self, cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
        cmd = [sys.executable if c == "python" else c for c in cmd]
        home = tempfile.mkdtemp(prefix="sdlc-home-")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": home, "LANG": "C.UTF-8",
               "PYTHONDONTWRITEBYTECODE": "1"}  # no credentials, no cloud config
        try:
            p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                               timeout=timeout, shell=False)
            return p.returncode, _tail(p.stdout + p.stderr)
        except subprocess.TimeoutExpired:
            return 124, f"Timed out after {timeout}s"
        finally:
            shutil.rmtree(home, ignore_errors=True)


class DockerExecutor(Executor):
    """Runs commands in a throw-away container: no network, no secrets, resource limits."""

    def __init__(self, image: str) -> None:
        self.image = image

    def run(self, cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
        docker = ["docker", "run", "--rm", "--network", "none", "--cpus", "2", "--memory", "2g",
                  "--pids-limit", "256", "--security-opt", "no-new-privileges",
                  "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
                  "-v", f"{cwd.resolve()}:/work", "-w", "/work", self.image]
        try:
            p = subprocess.run(docker + cmd, capture_output=True, text=True, timeout=timeout)
            return p.returncode, _tail(p.stdout + p.stderr)
        except subprocess.TimeoutExpired:
            return 124, f"Timed out after {timeout}s"
        except FileNotFoundError:
            return 127, "Docker is not installed or not on PATH."


def make_executor(cfg: SdlcConfig) -> Executor:
    return LocalExecutor() if cfg.exec_backend == ExecBackend.LOCAL else DockerExecutor(cfg.sandbox_image)


# ---------------------------------------------------------------- workspace


@dataclass
class Workspace:
    cfg: SdlcConfig
    root: Path
    executor: Executor
    policy: PathPolicy = field(default_factory=PathPolicy)
    written: set[str] = field(default_factory=set)  # files written via tools (to commit)
    base: str = ""  # commit of the default branch the work starts from

    # ------------------------------------------------------------ git

    def git(self, *args: str, cwd: Path | None = None, check: bool = True) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "GH_", "GIT_ASKPASS"))}
        env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "sdlc-agent-team",
                    "GIT_AUTHOR_EMAIL": "sdlc-agent-team@users.noreply.github.com",
                    "GIT_COMMITTER_NAME": "sdlc-agent-team",
                    "GIT_COMMITTER_EMAIL": "sdlc-agent-team@users.noreply.github.com"})
        p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd or self.root,
                           env=env, capture_output=True, text=True)
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
        return p.stdout

    def prepare_branch(self) -> None:
        """Check out agent/issue-N from the default branch (reuse it if it already exists)."""
        default = self.cfg.default_branch
        self.base = self.git("rev-parse", f"origin/{default}").strip()
        exists = self.git("rev-parse", "--verify", "--quiet", f"origin/{self.cfg.branch}", check=False).strip()
        start = f"origin/{self.cfg.branch}" if exists else f"origin/{default}"
        self.git("checkout", "-B", self.cfg.branch, start)

    def changed_files(self) -> list[str]:
        out = self.git("diff", "--name-only", self.base)
        untracked = self.git("ls-files", "--others", "--exclude-standard")
        return sorted({*out.split(), *untracked.split()})

    def diff(self, limit: int = 30000) -> str:
        self.git("add", "-N", "--", *self.written) if self.written else None
        return _tail(self.git("diff", self.base), limit) or "(no changes)"

    # ------------------------------------------------------------ tools

    def tools_for(self, role: str) -> list[Callable]:
        policy, root, cfg = self.policy, self.root, self.cfg

        def list_files(path: str = ".") -> str:
            """List files and folders below a workspace path (max 300 entries)."""
            try:
                rel = policy.check_read(role, path)
            except PermissionError as e:
                return f"ERROR: {e}"
            base = root / rel
            if not base.exists():
                return f"ERROR: {rel} does not exist."
            entries = []
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                for name in sorted(filenames):
                    entries.append(str((Path(dirpath) / name).relative_to(root)))
                    if len(entries) >= 300:
                        return "\n".join(entries) + "\n... (truncated)"
            return "\n".join(entries) or "(empty)"

        def read_file(path: str, start_line: int = 1, max_lines: int = 400) -> str:
            """Read a text file from the workspace, with line numbers."""
            try:
                rel = policy.check_read(role, path)
                lines = (root / rel).read_text(encoding="utf-8", errors="replace").splitlines()
            except (PermissionError, OSError) as e:
                return f"ERROR: {e}"
            start = max(1, start_line)
            chunk = lines[start - 1:start - 1 + max_lines]
            body = "\n".join(f"{i:5}  {line}" for i, line in enumerate(chunk, start))
            more = f"\n... ({len(lines) - (start - 1 + len(chunk))} more lines)" if start - 1 + len(chunk) < len(lines) else ""
            return body + more

        def grep(pattern: str, path: str = ".") -> str:
            """Search a regular expression in workspace text files (max 100 matches)."""
            try:
                rx = re.compile(pattern)
                rel = policy.check_read(role, path)
            except (re.error, PermissionError) as e:
                return f"ERROR: {e}"
            hits: list[str] = []
            for dirpath, dirnames, filenames in os.walk(root / rel):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for name in filenames:
                    f = Path(dirpath) / name
                    frel = str(f.relative_to(root))
                    try:
                        policy.check_read(role, frel)
                        text = f.read_text(encoding="utf-8")
                    except (PermissionError, OSError, UnicodeDecodeError):
                        continue
                    for no, line in enumerate(text.splitlines(), 1):
                        if rx.search(line):
                            hits.append(f"{frel}:{no}: {line.strip()[:200]}")
                            if len(hits) >= 100:
                                return "\n".join(hits) + "\n... (truncated)"
            return "\n".join(hits) or "(no matches)"

        def write_file(path: str, content: str) -> str:
            """Create or overwrite a file in the workspace with the given content."""
            try:
                rel = policy.check_write(role, path)
            except PermissionError as e:
                return f"ERROR: {e}"
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            self.written.add(rel)
            return f"Wrote {rel} ({len(content.splitlines())} lines)."

        def replace_in_file(path: str, old: str, new: str) -> str:
            """Replace one exact, unique occurrence of `old` with `new` in a workspace file."""
            try:
                rel = policy.check_write(role, path)
                text = (root / rel).read_text(encoding="utf-8")
            except (PermissionError, OSError) as e:
                return f"ERROR: {e}"
            count = text.count(old)
            if count != 1:
                return f"ERROR: `old` occurs {count} times in {rel}; it must occur exactly once."
            (root / rel).write_text(text.replace(old, new), encoding="utf-8")
            self.written.add(rel)
            return f"Updated {rel}."

        def run_command(name: str) -> str:
            """Run an allow-listed project command by name (see the list in your instructions)."""
            if name not in cfg.commands:
                policy.violations.append(Violation(role, "command", name))
                return f"ERROR: '{name}' is not allowed. Allowed: {', '.join(cfg.commands)}."
            code, out = self.executor.run(cfg.commands[name], root, cfg.budgets.command_timeout_s)
            return f"$ {' '.join(cfg.commands[name])}\nexit code: {code}\n{out}"

        def git_commit(message: str) -> str:
            """Commit the files you wrote. Message format: 'fix(scope): short description (#N)'."""
            try:
                check_commit_message(message, cfg.issue_number)
            except ValueError as e:
                return f"ERROR: {e}"
            files = sorted(self.written)
            if not files:
                return "ERROR: nothing to commit (no files written)."
            self.git("add", "--", *files)
            if not self.git("diff", "--cached", "--name-only").strip():
                return "ERROR: nothing to commit (files unchanged)."
            self.git("commit", "-m", message)
            return f"Committed {len(files)} file(s): {', '.join(files)}"

        def git_diff() -> str:
            """Show the full diff of the issue branch against the default branch."""
            return self.diff()

        def run_tests_on_default_branch() -> str:
            """Run the test command on the default branch with the tests from this branch
            (to prove a bug test fails before the fix)."""
            tmp = Path(tempfile.mkdtemp(prefix="sdlc-default-"))
            try:
                self.git("worktree", "add", "--detach", str(tmp), self.base)
                tests = [f for f in self.changed_files() if _match(f, ROLE_WRITE_ALLOW["tester"] or [])]
                for f in tests:
                    if (root / f).exists():
                        (tmp / f).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(root / f, tmp / f)
                code, out = self.executor.run(cfg.commands["test"], tmp, cfg.budgets.command_timeout_s)
                return (f"Default branch + {len(tests)} test file(s) from this branch\n"
                        f"exit code: {code}\n{out}")
            finally:
                self.git("worktree", "remove", "--force", str(tmp), check=False)
                shutil.rmtree(tmp, ignore_errors=True)

        read = [list_files, read_file, grep]
        write = [write_file, replace_in_file]
        return {
            "po": [],
            "architect": read,
            "coder": read + write + [run_command, git_commit, git_diff],
            "tester": read + write + [run_command, git_commit, git_diff, run_tests_on_default_branch],
            "reviewer": read + [git_diff],
            "docs": read + write + [git_commit, git_diff],
        }[role]


# ---------------------------------------------------------------- setup


def checkout(cfg: SdlcConfig, source: str, token: str | None = None) -> Workspace:
    """Clone *source* (GitHub "owner/name" or a local path) into the work directory."""
    root = (cfg.workdir / cfg.run_id / "repo").resolve()
    if root.exists():
        shutil.rmtree(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    ws = Workspace(cfg=cfg, root=root, executor=make_executor(cfg))

    local = Path(source)
    if local.exists():
        src = local.resolve()
        if not (src / ".git").exists():  # plain folder (e.g. the example) → make it a repo
            src = _init_repo_copy(src, cfg.workdir / cfg.run_id / "origin", cfg.default_branch)
        ws.git("clone", "--quiet", str(src), str(root), cwd=root.parent)
    else:
        url = f"https://github.com/{source}.git"
        args = ["clone", "--quiet", "--depth", "50", "--no-single-branch", url, str(root)]
        if token:  # header only for this command, never stored in the clone's config
            args = ["-c", f"http.extraHeader=Authorization: Bearer {token}", *args]
        ws.git(*args, cwd=root.parent)
    ws.prepare_branch()
    return ws


def _init_repo_copy(src: Path, dest: Path, branch: str) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*SKIP_DIRS))
    tmp = Workspace(cfg=None, root=dest, executor=LocalExecutor())  # type: ignore[arg-type]
    tmp.git("init", "--quiet", "-b", branch)
    tmp.git("add", "-A")
    tmp.git("commit", "--quiet", "-m", "initial import")
    return dest
