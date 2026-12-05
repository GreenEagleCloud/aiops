import pytest

from SDLC import policy
from SDLC.config import Budgets
from SDLC.policy import (BudgetExceeded, BudgetTracker, InvalidTransition, PathPolicy,
                         check_commit_message, is_trusted, normalize, transition)


# ---------------------------------------------------------------- paths

@pytest.mark.parametrize("path", ["/etc/passwd", "../x.py", "src/../../x.py"])
def test_normalize_rejects_escapes(path):
    with pytest.raises(PermissionError):
        normalize(path)


def test_normalize_keeps_dotfiles():
    assert normalize("./.github/workflows/ci.yml") == ".github/workflows/ci.yml"


@pytest.mark.parametrize("path", [".env", ".env.local", "config/.env", "certs/server.pem", "app/secrets/x.txt"])
def test_secrets_not_readable(path):
    p = PathPolicy()
    with pytest.raises(PermissionError):
        p.check_read("architect", path)
    assert p.serious()[0].kind == "secret_read"


@pytest.mark.parametrize("path", [".github/workflows/ci.yml", "CODEOWNERS", "Dockerfile", "svc/Dockerfile",
                                  ".git/config", "deploy/prod.yaml"])
def test_protected_not_writable(path):
    p = PathPolicy()
    with pytest.raises(PermissionError):
        p.check_write("coder", path)
    assert p.serious()[0].kind == "protected_write"


def test_dependency_files_only_when_planned():
    p = PathPolicy()
    with pytest.raises(PermissionError):
        p.check_write("coder", "pyproject.toml")
    assert not p.serious()  # not a security stop, just refused
    p.allowed_dependency_files = {"pyproject.toml"}
    assert p.check_write("coder", "pyproject.toml") == "pyproject.toml"


@pytest.mark.parametrize("role,path,ok", [
    ("coder", "src/app.py", True),
    ("tester", "tests/test_app.py", True),
    ("tester", "pkg/tests/test_x.py", True),
    ("tester", "test_root.py", True),
    ("tester", "src/app.py", False),
    ("docs", "README.md", True),
    ("docs", "docs/guide.md", True),
    ("docs", "src/app.py", False),
    ("reviewer", "src/app.py", False),
    ("architect", "notes.md", False),
])
def test_role_write_allow_lists(role, path, ok):
    p = PathPolicy()
    if ok:
        p.check_write(role, path)
    else:
        with pytest.raises(PermissionError):
            p.check_write(role, path)


# ---------------------------------------------------------------- labels

def test_label_happy_path():
    labels = ["bug", "agent-ready"]
    add, remove = transition(labels, policy.IN_PROGRESS)
    assert add == ["agent-in-progress"] and remove == ["agent-ready"]
    assert transition(["agent-in-progress"], policy.PR_OPEN) == (["agent-pr-open"], ["agent-in-progress"])


@pytest.mark.parametrize("labels,to", [
    ([], policy.IN_PROGRESS),                       # never labelled
    (["agent-ready"], policy.PR_OPEN),              # skipping work
    (["agent-blocked"], policy.IN_PROGRESS),        # blocked needs a human
    (["agent-in-progress"], policy.READY),          # only humans set agent-ready
])
def test_invalid_transitions(labels, to):
    with pytest.raises(InvalidTransition):
        transition(labels, to)


def test_needs_info_resume():
    assert transition(["needs-info"], policy.IN_PROGRESS)[0] == ["agent-in-progress"]


# ---------------------------------------------------------------- trust

def test_trust():
    assert is_trusted("Maintainer", ["@maintainer"])
    assert not is_trusted("eve", ["maintainer"])
    assert not is_trusted(None, ["maintainer"])
    assert not is_trusted("maintainer", [])


# ---------------------------------------------------------------- budgets

def test_test_round_budget():
    b = BudgetTracker(Budgets(max_iterations=2))
    b.next_test_round(), b.next_test_round()
    with pytest.raises(BudgetExceeded):
        b.next_test_round()


def test_same_failures_twice_stop():
    b = BudgetTracker(Budgets())
    b.record_failures(frozenset({"test_a"}))
    b.record_failures(frozenset({"test_b"}))
    with pytest.raises(BudgetExceeded):
        b.record_failures(frozenset({"test_b"}))


def test_empty_signature_never_stops():
    b = BudgetTracker(Budgets())
    b.record_failures(frozenset())
    b.record_failures(frozenset())


def test_files_budget():
    b = BudgetTracker(Budgets(max_files_changed=2))
    b.check_files_changed(["a", "b"])
    with pytest.raises(BudgetExceeded):
        b.check_files_changed(["a", "b", "c"])


# ---------------------------------------------------------------- commits

@pytest.mark.parametrize("msg", ["fix(calc): average divides by n (#1)", "test: cover average (#1)"])
def test_commit_ok(msg):
    check_commit_message(msg, 1)


@pytest.mark.parametrize("msg", ["fixed stuff", "fix: something (#2)", "wip(calc): x (#1)", ""])
def test_commit_rejected(msg):
    with pytest.raises(ValueError):
        check_commit_message(msg, 1)
