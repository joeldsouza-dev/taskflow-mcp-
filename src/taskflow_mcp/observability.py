"""Structured logging, secret redaction, and tool audit events."""

import logging
import sys
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

SENSITIVE_PARTS = ("authorization", "token", "secret", "password", "cookie")


def redact_secrets(logger: Any, method_name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    del logger, method_name

    def clean(value: Any, key: str = "") -> Any:
        if any(part in key.lower() for part in SENSITIVE_PARTS):
            return "[REDACTED]"
        if isinstance(value, dict):
            return {k: clean(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        return value

    return {key: clean(value, key) for key, value in event_dict.items()}


def setup_logging(level: str) -> None:
    timestamper = structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp")
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        timestamper,
        add_trace_context,
        redact_secrets,
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ]
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=processors[:-1],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )


def add_trace_context(logger: Any, method_name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    del logger, method_name
    context = trace.get_current_span().get_span_context()
    if context.is_valid:
        event_dict["trace_id"] = f"{context.trace_id:032x}"
        event_dict["span_id"] = f"{context.span_id:016x}"
    return event_dict


def setup_tracing(settings: Any) -> TracerProvider | None:
    endpoint = settings.otel_exporter_otlp_endpoint
    if not endpoint:
        return None
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.otel_service_name,
                "service.version": "0.1.0",
                "deployment.environment.name": "local",
            }
        )
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    trace.set_tracer_provider(provider)
    return provider


def audit(
    *,
    tool: str,
    outcome: str,
    subject: str,
    client_id: str,
    scopes: list[str],
    duration_ms: float,
    arg_names: list[str],
    task_id: int | None,
    exception_type: str | None = None,
) -> None:
    fields: dict[str, Any] = {
        "audit": True,
        "tool": tool,
        "outcome": outcome,
        "subject": subject,
        "client_id": client_id,
        "scopes": scopes,
        "duration_ms": duration_ms,
        "arg_names": arg_names,
    }
    if task_id is not None:
        fields["task_id"] = task_id
    if exception_type is not None:
        fields["exception_type"] = exception_type
    structlog.get_logger("taskflow.audit").info("tool_call", **fields)
