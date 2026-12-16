"""OpenTelemetry-Setup: Traces nach Cloud Trace, Metriken nach Cloud Monitoring (Hands-on Folie 172)."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from app import telemetry


@pytest.fixture
def setup(monkeypatch):
    """configure_telemetry mit Fake-Exportern; globale Provider werden abgefangen."""
    import google.adk.telemetry.google_cloud as gcp
    import google.auth
    import opentelemetry.instrumentation.fastapi as fastapi_instr
    import opentelemetry.instrumentation.httpx as httpx_instr
    import opentelemetry.instrumentation.requests as requests_instr
    from opentelemetry import metrics, trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )

    calls: dict = {}
    reader = InMemoryMetricReader()

    def fake_exporters(**kwargs):
        calls["exporter_kwargs"] = kwargs
        return SimpleNamespace(
            span_processors=[SimpleSpanProcessor(InMemorySpanExporter())],
            metric_readers=[reader] if kwargs.get("enable_cloud_metrics") else [],
            log_record_processors=[],
        )

    monkeypatch.setattr(telemetry, "_initialised", False)
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.delenv("OTEL_METRICS_ENABLED", raising=False)
    monkeypatch.setattr(google.auth, "default", lambda scopes=None: (object(), "p"))
    monkeypatch.setattr(gcp, "get_gcp_exporters", fake_exporters)
    monkeypatch.setattr(trace, "set_tracer_provider", lambda p: calls.__setitem__("tracer", p))
    monkeypatch.setattr(metrics, "set_meter_provider", lambda p: calls.__setitem__("meter", p))
    monkeypatch.setattr(fastapi_instr.FastAPIInstrumentor, "instrument_app", staticmethod(lambda app: None))
    monkeypatch.setattr(httpx_instr.HTTPXClientInstrumentor, "instrument", lambda self: None)
    monkeypatch.setattr(requests_instr.RequestsInstrumentor, "instrument", lambda self: None)
    return calls, reader


def test_traces_and_metrics_are_exported(setup):
    calls, reader = setup
    telemetry.configure_telemetry(FastAPI())

    assert calls["exporter_kwargs"]["enable_cloud_tracing"] is True
    assert calls["exporter_kwargs"]["enable_cloud_metrics"] is True
    assert "tracer" in calls

    # Ein Wert über den MeterProvider kommt beim Reader an (wie die ADK-Metriken).
    meter = calls["meter"].get_meter("gcp.vertex.agent")
    meter.create_histogram("gen_ai.execute_tool.duration", unit="s").record(0.25)
    names = [m.name for rm in reader.get_metrics_data().resource_metrics
             for sm in rm.scope_metrics for m in sm.metrics]
    assert names == ["gen_ai.execute_tool.duration"]


def test_metrics_can_be_switched_off(setup, monkeypatch):
    calls, _ = setup
    monkeypatch.setenv("OTEL_METRICS_ENABLED", "false")
    telemetry.configure_telemetry(FastAPI())

    assert calls["exporter_kwargs"]["enable_cloud_metrics"] is False
    assert "tracer" in calls and "meter" not in calls


def test_disabled_installs_nothing(setup, monkeypatch):
    calls, _ = setup
    monkeypatch.setenv("OTEL_ENABLED", "false")
    telemetry.configure_telemetry(FastAPI())

    assert calls == {}
