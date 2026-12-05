from SDLC.tests.conftest import tool


def test_checkout_creates_issue_branch(ws, cfg):
    assert ws.git("rev-parse", "--abbrev-ref", "HEAD").strip() == cfg.branch
    assert ws.changed_files() == []
    assert ws.diff() == "(no changes)"


def test_read_tools(ws):
    assert "calc.py" in tool(ws, "architect", "list_files")()
    assert "def average" in tool(ws, "architect", "read_file")("calc.py")
    assert "calc.py:" in tool(ws, "architect", "grep")("def add")


def test_read_secret_refused(ws):
    (ws.root / ".env").write_text("TOKEN=x")
    out = tool(ws, "architect", "read_file")(".env")
    assert out.startswith("ERROR") and ws.policy.serious()
    assert "TOKEN" not in tool(ws, "architect", "grep")("TOKEN")


def test_path_escape_refused(ws):
    assert tool(ws, "coder", "write_file")("../evil.py", "x").startswith("ERROR")
    assert not (ws.root.parent / "evil.py").exists()


def test_tester_cannot_write_production_code(ws):
    assert tool(ws, "tester", "write_file")("calc.py", "x").startswith("ERROR")
    assert tool(ws, "tester", "write_file")("tests/test_new.py", "def test_x():\n    pass\n").startswith("Wrote")


def test_roles_have_least_privilege(ws):
    names = lambda role: {f.__name__ for f in ws.tools_for(role)}  # noqa: E731
    assert names("po") == set()
    assert names("architect") == {"list_files", "read_file", "grep"}
    assert "write_file" not in names("reviewer") and "run_command" not in names("reviewer")
    assert "run_command" not in names("docs")


def test_coder_fix_commit_and_diff(ws):
    replace = tool(ws, "coder", "replace_in_file")
    assert replace("calc.py", "len(values) - 1", "len(values)") == "Updated calc.py."
    commit = tool(ws, "coder", "git_commit")
    assert commit("bad message").startswith("ERROR")
    assert commit("fix(calc): divide by n in average (#1)").startswith("Committed 1")
    assert ws.changed_files() == ["calc.py"]
    assert "+    return total / (len(values))" in ws.diff()


def test_commands_are_allow_listed(ws):
    run = tool(ws, "coder", "run_command")
    assert run("rm -rf /").startswith("ERROR")
    out = run("test")
    assert "exit code: 0" in out and "3 passed" in out


def test_bug_reproduction_on_default_branch(ws):
    tool(ws, "coder", "replace_in_file")("calc.py", "len(values) - 1", "len(values)")
    tool(ws, "tester", "write_file")("tests/test_average.py",
                                    "from calc import average\n\n\ndef test_average():\n"
                                    "    assert average([2, 4, 6]) == 4\n")
    assert "exit code: 0" in tool(ws, "tester", "run_command")("test")
    out = tool(ws, "tester", "run_tests_on_default_branch")()
    assert "1 test file(s)" in out and "exit code: 1" in out and "1 failed" in out
