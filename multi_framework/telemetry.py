import config
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


def setup_telemetry(service_name: str) -> TracerProvider:
    endpoint = config.OTEL_EXPORTER_OTLP_ENDPOINT

    provider = TracerProvider()
    exporter = OTLPSpanExporter(endpoint=endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))

    # W3C TraceContext propagator — reads and writes traceparent headers
    set_global_textmap(
        CompositePropagator([TraceContextTextMapPropagator()])
    )

    trace.set_tracer_provider(provider)
    return provider
