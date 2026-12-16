"""Local dependencies started with the app (offline: no process is started)."""

from __future__ import annotations

import socket

import pytest

from app import local_services
from app.local_services import LocalService


def _svc(url: str, **kw) -> LocalService:
    return LocalService(name="svc", url=url, command=["python", "-c", "pass"], **kw)


@pytest.fixture
def popen_calls(monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(local_services.subprocess, "Popen",
                        lambda cmd, **kw: calls.append(cmd) or pytest.fail("must not start"))
    monkeypatch.setattr(local_services.atexit, "register", lambda *a: None)
    return calls


def test_services_match_the_configured_urls():
    by_name = {s.name: s for s in local_services.services()}
    assert set(by_name) == {"eventfrog-mcp", "summary-critic"}
    assert by_name["eventfrog-mcp"].env["MCP_TRANSPORT"] == "streamable-http"
    assert by_name["summary-critic"].env["GOOGLE_CLOUD_LOCATION"] == local_services.config.LLM_LOCATION


def test_host_port_and_locality():
    assert _svc("http://localhost:8001/mcp").host_port == ("localhost", 8001)
    assert _svc("https://critic.hf.space").host_port == ("critic.hf.space", 443)
    assert not _svc("https://critic.hf.space").is_local


def test_remote_url_is_skipped(monkeypatch, popen_calls):
    monkeypatch.setattr(local_services, "services", lambda: [_svc("https://events.example.run.app/mcp")])
    assert local_services.start_local_services(timeout=0) == []


def test_running_service_is_not_started_twice(monkeypatch, popen_calls):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        monkeypatch.setattr(local_services, "services", lambda: [_svc(f"http://localhost:{port}")])
        assert local_services.start_local_services(timeout=0) == []


def test_missing_variable_skips_the_service(monkeypatch, popen_calls):
    monkeypatch.delenv("SOME_API_KEY", raising=False)
    monkeypatch.setattr(local_services, "services",
                        lambda: [_svc("http://localhost:1", required_env=("SOME_API_KEY",))])
    assert local_services.start_local_services(timeout=0) == []
