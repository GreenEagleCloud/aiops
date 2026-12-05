import json
from pathlib import Path

from SDLC.config import Writes
from SDLC.github import Gateway, IssueFile

ISSUES = Path(__file__).resolve().parents[1] / "examples" / "issues"


class FakeApi:
    def __init__(self):
        self.calls = []

    def comment(self, n, body):
        self.calls.append(("comment", n, body))

    def set_labels(self, n, add, remove):
        self.calls.append(("labels", n, add, remove))

    def open_pr(self, head, base, title, body):
        self.calls.append(("pr", head, base, title))
        return "https://github.com/o/r/pull/1"


def _outbox(gw):
    return [json.loads(line) for line in gw.outbox.path.read_text().splitlines()]


def test_issue_file_reader():
    issue = IssueFile(ISSUES / "bug_average.json").get_issue(1)
    assert issue.number == 1 and "agent-ready" in issue.labels and issue.labeled_by == "maintainer"


def test_writes_none_goes_to_outbox(cfg):
    api = FakeApi()
    gw = Gateway(cfg, IssueFile(ISSUES / "bug_average.json"), api, token="t")
    gw.comment("hello")
    gw.set_labels(["agent-in-progress"], ["agent-ready"])
    assert gw.open_pr("title", "body") is None
    assert api.calls == []
    assert [e["action"] for e in _outbox(gw)] == ["comment", "labels", "pull_request"]
    assert gw.wait_for_ci("x")[0] is True


def test_writes_comments_allows_comments_not_pr(cfg):
    cfg.writes = Writes.COMMENTS
    api = FakeApi()
    gw = Gateway(cfg, None, api, token="t")
    gw.comment("hello")
    assert gw.open_pr("title", "body") is None
    assert api.calls == [("comment", 1, "hello")]
    assert _outbox(gw)[0]["action"] == "pull_request"


def test_writes_all_opens_pr(cfg):
    cfg.writes = Writes.ALL
    api = FakeApi()
    gw = Gateway(cfg, None, api, token="t")
    assert gw.open_pr("title", "body") == "https://github.com/o/r/pull/1"
    assert api.calls == [("pr", "agent/issue-1", "main", "title")]


def test_no_api_never_writes(cfg):
    cfg.writes = Writes.ALL
    gw = Gateway(cfg, None, None, token=None)
    gw.comment("x")
    assert _outbox(gw)[0]["action"] == "comment"
