"""OpenTelemetry setup — exports traces to Cloud Trace and metrics to Cloud Monitoring.

ADK already emits OTel spans following the GenAI semantic conventions
(``invoke_agent``, ``generate_content``, ``execute_tool``, ...) through the
global tracer provider, so installing a provider here is enough to capture the
full agent execution flow alongside FastAPI / httpx / requests HTTP spans.

ADK also records metrics through the global meter provider (meter
``gcp.vertex.agent``): durations of agent, workflow and tool executions
(``gen_ai.invoke_agent.duration``, ``gen_ai.invoke_workflow.duration``,
``gen_ai.execute_tool.duration``) and token usage
(``gen_ai.client.inference.usage.input_tokens`` / ``output_tokens`` ...).
Without a meter provider these values are dropped; installing one here sends
them to Cloud Monitoring.

Both are exported with ADK's ``get_gcp_exporters`` helper over OTLP to
``telemetry.googleapis.com`` (the replacement for the deprecated
``CloudTraceSpanExporter``). This needs the Telemetry API enabled and, on the
runtime service account, ``roles/cloudtrace.agent`` for traces and
``roles/monitoring.metricWriter`` for metrics (scripts/setup_iam.sh).
Overview of logging, metrics, tracing and audit logs: docs/observability.md.

Behaviour:
- On Cloud Run (``K_SERVICE`` set) — enabled by default.
- Locally — disabled unless ``OTEL_ENABLED=true``.
- Force-disable anywhere with ``OTEL_ENABLED=false``.
- Metrics follow ``OTEL_ENABLED``; ``OTEL_METRICS_ENABLED=false`` keeps the
  traces but turns the metrics off.
"""

from __future__ import annotations

import os

import structlog
from fastapi import FastAPI

from app.config import GOOGLE_CLOUD_PROJECT, IS_CLOUD_RUN

logger = structlog.get_logger(__name__)

_initialised = False


_TRUE = {"1", "true", "yes", "on"}


def _enabled() -> bool:
    override = os.getenv("OTEL_ENABLED")
    if override is not None:
        return override.strip().lower() in _TRUE
    return IS_CLOUD_RUN


def _metrics_enabled() -> bool:
    """Metrics are on whenever telemetry is on, unless OTEL_METRICS_ENABLED says no."""
    return os.getenv("OTEL_METRICS_ENABLED", "true").strip().lower() in _TRUE


def configure_telemetry(app: FastAPI) -> None:
    """Install the Cloud Trace (OTLP) exporter and instrument the FastAPI app.

    Safe to call multiple times — only the first call has effect.
    """
    global _initialised
    if _initialised:
        return

    if not _enabled():
        logger.info("telemetry.disabled", reason="OTEL_ENABLED not set and not on Cloud Run")
        return

    try:
        import google.auth
        from google.adk.telemetry.google_cloud import get_gcp_exporters
        from opentelemetry import metrics, trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.instrumentation.requests import RequestsInstrumentor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
    except ImportError as exc:
        logger.warning("telemetry.import_failed", error=str(exc))
        return

    service_name = os.getenv("K_SERVICE", "agentic-ai-engineering")
    sample_ratio = float(os.getenv("OTEL_TRACES_SAMPLER_RATIO", "1.0"))
    with_metrics = _metrics_enabled()

    try:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        hooks = get_gcp_exporters(
            enable_cloud_tracing=True,
            enable_cloud_metrics=with_metrics,
            google_auth=(credentials, GOOGLE_CLOUD_PROJECT),
        )
    except Exception as exc:  # no ADC credentials, etc.
        logger.warning("telemetry.exporter_failed", error=str(exc))
        return

    if not hooks.span_processors:
        logger.warning("telemetry.no_exporter", reason="OTLP exporter unavailable")
        return

    resource = Resource.create(
        {SERVICE_NAME: service_name, "gcp.project_id": GOOGLE_CLOUD_PROJECT}
    )
    provider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(sample_ratio)),
    )
    for processor in hooks.span_processors:
        provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)

    # ADK fetched its meter at import time from the global proxy provider; the
    # proxy forwards to this provider from now on.
    if hooks.metric_readers:
        metrics.set_meter_provider(
            MeterProvider(resource=resource, metric_readers=list(hooks.metric_readers))
        )
    elif with_metrics:
        logger.warning("telemetry.no_metric_exporter", reason="OTLP metric exporter unavailable")

    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument()
    RequestsInstrumentor().instrument()

    _initialised = True
    logger.info(
        "telemetry.enabled",
        exporter="otlp:telemetry.googleapis.com",
        traces=True,
        metrics=bool(hooks.metric_readers),
        project=GOOGLE_CLOUD_PROJECT,
        service=service_name,
        sample_ratio=sample_ratio,
    )
