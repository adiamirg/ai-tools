"""
Minimal OTLP HTTP collector server.
Receives traces from agents over HTTP/protobuf and pretty-prints them.

Run: python otel_server.py
"""
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from opentelemetry.proto.collector.trace.v1 import (
    trace_service_pb2,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[
        logging.FileHandler("otel.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

HOST = "0.0.0.0"
PORT = 4318


def _hex(b: bytes) -> str:
    return b.hex()


def _ns_to_ms(ns: int) -> float:
    return ns / 1_000_000


def _attr_value(v) -> object:
    """Extract the actual value from a protobuf AnyValue."""
    kind = v.WhichOneof("value")
    if kind == "string_value":  return v.string_value
    if kind == "int_value":     return v.int_value
    if kind == "double_value":  return v.double_value
    if kind == "bool_value":    return v.bool_value
    if kind == "bytes_value":   return v.bytes_value.hex()
    if kind == "array_value":   return [_attr_value(i) for i in v.array_value.values]
    if kind == "kvlist_value":  return {
        kv.key: _attr_value(kv.value)
        for kv in v.kvlist_value.values
    }
    return None


def _handle_trace_request(body: bytes) -> None:
    """Deserialize an ExportTraceServiceRequest and log every span."""
    req = trace_service_pb2.ExportTraceServiceRequest()
    req.ParseFromString(body)

    for rs in req.resource_spans:
        svc = next(
            (
                a.value.string_value
                for a in rs.resource.attributes
                if a.key == "service.name"
            ),
            "unknown-service",
        )
        for ss in rs.scope_spans:
            scope = ss.scope.name or "unknown-scope"
            for span in ss.spans:
                duration_ms = (
                    _ns_to_ms(span.end_time_unix_nano)
                    - _ns_to_ms(span.start_time_unix_nano)
                )
                attrs = {
                    a.key: _attr_value(a.value)
                    for a in span.attributes
                }
                parent = _hex(span.parent_span_id) if span.parent_span_id else "root"
                log.info(
                    f"\n[TRACE]"
                    f"\n  service  = {svc}"
                    f"\n  scope    = {scope}"
                    f"\n  span     = {span.name}"
                    f"\n  trace_id = {_hex(span.trace_id)}"
                    f"\n  span_id  = {_hex(span.span_id)}"
                    f"\n  parent   = {parent}"
                    f"\n  duration = {duration_ms:.2f} ms"
                    f"\n  attrs    = {attrs}"
                )


class OTLPHandler(BaseHTTPRequestHandler):

    def do_POST(self):
        if self.path == "/v1/traces":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                _handle_trace_request(body)
            except Exception as exc:
                log.error(f"[ERROR] failed to parse trace: {exc}", exc_info=True)
                self.send_response(500)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        # Suppress default HTTP access logs — our span logs are enough
        pass


def serve():
    server = HTTPServer((HOST, PORT), OTLPHandler)
    log.info(f"[otel_server] listening on {HOST}:{PORT} (HTTP / OTLP)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("[otel_server] shutting down")
        server.server_close()


if __name__ == "__main__":
    serve()
