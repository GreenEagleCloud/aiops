# Logging, metrics, tracing and audit logs in GCP

Investigation for hands-on slide 172. Describes which services Google Cloud offers for
observing an application, which of them this engine uses, and how OpenTelemetry is set
up in ADK and GCP.

## The four pillars at a glance

| Pillar | GCP service | Question it answers | In this engine |
|---|---|---|---|
| Logging | Cloud Logging | What happened? | Structured JSON logs (structlog), linked to traces |
| Metrics | Cloud Monitoring | How many, how fast, how often? | Cloud Run built-in metrics and ADK metrics via OpenTelemetry |
| Tracing | Cloud Trace | Where does the time of a turn go? | ADK spans and HTTP spans via OpenTelemetry |
| Audit logs | Cloud Audit Logs (part of Cloud Logging) | Who changed or read which resource? | Admin Activity logs (always on), no extra configuration |

## Logging

**Cloud Logging** collects everything a Cloud Run container writes to stdout and stderr.
If a line is valid JSON, it is stored as a structured entry and its fields can be filtered.

How the engine does it ([config.py](../app/config.py), `configure_logging()`):

- **Locally** (`LOG_ENV=console`): colored, readable output in the terminal.
- **Cloud Run** (`LOG_ENV=gcp`, automatic when `K_SERVICE` is set): one JSON line per
  entry. `level` becomes `severity` (`INFO`, `WARNING`, `ERROR`), so Cloud Logging
  recognizes the severity.
- **Link to traces:** `_inject_otel_trace_context()` writes the active trace and span ID
  into the fields `logging.googleapis.com/trace` and `logging.googleapis.com/spanId`.
  The console shows a "View trace" link on the log entry, and the trace shows the logs
  of a span.
- **Content:** per turn, among others, "User message received", tool calls of the
  handlers and "Session after turn" with the state and the events of the turn.

Queries:

```bash
# Warnings and errors of the app
gcloud logging read 'resource.type="cloud_run_revision"
  AND resource.labels.service_name="agentic-ai-engineering"
  AND severity>=WARNING' --limit=20 --freshness=1d

# Logs of a sidecar (MCP server)
gcloud logging read 'resource.type="cloud_run_revision"
  AND labels.container_name="eventfrog-mcp"' --limit=20
```

In the console: **Logging → Logs Explorer**, resource "Cloud Run Revision".

## Metrics

**Cloud Monitoring** stores time series, shows them in dashboards and triggers
notifications (alerting policies).

**Without any code of your own**, Cloud Run provides metrics such as request count,
latency, instance count, and CPU and memory utilization of the containers
(`run.googleapis.com/request_count`, `request_latencies`, `container/instance_count`,
`container/cpu/utilizations`, `container/memory/utilizations`).

**Agent metrics from ADK:** through OpenTelemetry (meter `gcp.vertex.agent`), ADK records
among others:

| Metric | Content |
|---|---|
| `gen_ai.invoke_agent.duration` | Duration of an agent invocation (s) |
| `gen_ai.invoke_workflow.duration` | Duration of a workflow, e.g. the Concept Team (s) |
| `gen_ai.execute_tool.duration` | Duration of a tool call (s) |
| `gen_ai.client.operation.duration` | Duration of a model call (s) |
| `gen_ai.client.inference.usage.input_tokens` | Input tokens used |
| `gen_ai.client.inference.usage.output_tokens` | Output tokens generated |

These values used to be dropped because no meter provider was installed. Now
[telemetry.py](../app/telemetry.py) installs a `MeterProvider` with the OTLP exporter
from `get_gcp_exporters(enable_cloud_metrics=True)`. It sends the values periodically to
`telemetry.googleapis.com`, from where they reach Cloud Monitoring. With
`OTEL_METRICS_ENABLED=false` only the traces stay active.

In the console: **Monitoring → Metrics Explorer**, search for `gen_ai`. From there you
can build dashboards, e.g. tokens per hour or the slowest tools, and alerts, e.g. when
token usage rises sharply.

## Tracing

**Cloud Trace** shows how the time of a request is distributed over its individual steps.
A trace consists of nested spans.

ADK creates spans following the OpenTelemetry conventions for generative AI:

- `invoke_agent <name>`: an agent invocation, containing
- `generate_content <model>`: a model call, with token counts as attributes,
- `execute_tool <tool>`: a tool call.

On top of that come the spans of the FastAPI, `httpx` and `requests` instrumentations.
This way the same trace also shows the HTTP calls to the MCP server, the A2A critic and
external APIs.

In the console: **Trace → Trace Explorer**, filter by service `agentic-ai-engineering`.
A Concept Team turn then shows how long research, concept and challenger take and which
tools they call.

## Audit logs

**Cloud Audit Logs** record access to GCP resources, separately from the application logs:

| Type | Content | Default |
|---|---|---|
| Admin Activity | Creating, changing, deleting resources (e.g. deploy, IAM change, creating a bucket) | Always on, free, cannot be disabled |
| System Event | Actions by Google systems on resources | Always on |
| Data Access | Reading and writing data (e.g. objects in Cloud Storage, calls to Agent Platform) | Off by default; can be enabled per service, billed by volume |
| Policy Denied | Access denied by security policies | On |

The engine needs no configuration of its own: deploys via Cloud Build, IAM bindings from
`scripts/setup_iam.sh` and the creation of buckets appear in the Admin Activity log
automatically. Data Access logs for Agent Platform or Cloud Storage are not enabled; that
only pays off when you need to trace who read which data.

```bash
# Who last changed something in Cloud Run or IAM?
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Factivity"
  AND (protoPayload.serviceName="run.googleapis.com"
       OR protoPayload.methodName:"SetIamPolicy")' \
  --limit=10 --format="table(timestamp, protoPayload.authenticationInfo.principalEmail, protoPayload.methodName)"
```

In the console: **Logging → Logs Explorer**, log name "cloudaudit.googleapis.com/activity".

## Setting up OpenTelemetry in ADK and GCP

[telemetry.py](../app/telemetry.py), called in `create_app()`:

1. Check whether telemetry is on: always on Cloud Run, locally only with
   `OTEL_ENABLED=true`.
2. `get_gcp_exporters(enable_cloud_tracing=True, enable_cloud_metrics=...)` from
   `google.adk.telemetry.google_cloud` returns span processors and metric readers for the
   OTLP export to `telemetry.googleapis.com`.
3. Set a `TracerProvider` with sampling (`OTEL_TRACES_SAMPLER_RATIO`) and a
   `MeterProvider` as global providers. ADK gets its tracer and meter from the global API
   and therefore uses these providers automatically.
4. Instrument FastAPI, `httpx` and `requests`.

Prerequisites (`scripts/setup_iam.sh`):

- APIs: `telemetry.googleapis.com`, `monitoring.googleapis.com`, `logging.googleapis.com`
- Roles of the runtime service account: `roles/cloudtrace.agent` (traces),
  `roles/monitoring.metricWriter` (metrics), `roles/logging.logWriter` (logs)

Try it locally:

```bash
gcloud auth application-default login
OTEL_ENABLED=true uv run python agentic_ai_main.py
```

The log then shows `telemetry.enabled` with `traces=True` and `metrics=True`. After a few
chat messages, traces appear in the console within seconds and metrics after about a
minute.

## Costs

- Cloud Logging: the first 50 GiB per project and month are free.
- Cloud Trace: the first 2.5 million spans per month are free.
- Cloud Monitoring: Cloud Run metrics are free; custom metrics are billed by volume, with
  a free monthly allotment.
- Admin Activity logs are free; Data Access logs are not.

For running the course, the free allotments are enough. To save costs, set
`OTEL_TRACES_SAMPLER_RATIO` below 1.0 or `OTEL_METRICS_ENABLED=false`. Current prices are
on the Google Cloud pricing pages.
