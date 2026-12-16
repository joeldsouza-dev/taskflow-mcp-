import structlog
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from taskflow_mcp.observability import add_trace_context
from taskflow_mcp.store import TaskStore
from taskflow_mcp.tools import Principal, create_task


async def test_tool_and_sqlite_spans_share_trace_and_audit_context(tmp_path) -> None:  # type: ignore[no-untyped-def]
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    store = TaskStore(tmp_path / "trace.db")
    await store.init()
    principal = Principal("alice", "writer", frozenset({"tasks.write", "tasks.read"}))
    with trace.get_tracer("test").start_as_current_span("http request"):
        with structlog.testing.capture_logs(processors=[add_trace_context]) as logs:
            await create_task(principal, store, "Title")
    spans = exporter.get_finished_spans()
    tool_span = next(span for span in spans if span.name == "tools/call create_task")
    db_span = next(span for span in spans if span.name == "sqlite INSERT")
    assert tool_span.context.trace_id == db_span.context.trace_id
    assert tool_span.attributes["taskflow.outcome"] == "success"
    audit_event = next(event for event in logs if event.get("event") == "tool_call")
    assert audit_event["trace_id"] == f"{tool_span.context.trace_id:032x}"
    assert audit_event["tool"] == "create_task"
    provider.shutdown()
