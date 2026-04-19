import httpx
from opentelemetry import trace, propagate

from telemetry import setup_telemetry
import config

RESEARCH_URL = "http://localhost:8001/research"
WRITER_URL   = "http://localhost:8002/write"


def _carrier() -> dict:
    """Return headers dict with current span's traceparent injected."""
    headers = {}
    propagate.inject(headers)
    return headers


def main():
    setup_telemetry("orchestrator")
    tracer = trace.get_tracer("orchestrator")

    topic = "The future of remote work in 2026"

    with tracer.start_as_current_span("blog-pipeline") as root_span:
        root_span.set_attribute("pipeline.topic", topic)

        # ── Call Agent 1 ──────────────────────────────────────────────
        print("Calling research service (Agent 1)...")
        with httpx.Client(timeout=120) as client:
            response = client.post(
                RESEARCH_URL,
                json={"topic": topic},
                headers=_carrier()
            )
            response.raise_for_status()
            research_brief = response.json()["brief"]

        print(f"\n--- Research Brief (preview) ---\n{research_brief[:400]}...\n")

        # ── Call Agent 2 ──────────────────────────────────────────────
        print("Calling writer service (Agent 2)...")
        with httpx.Client(timeout=120) as client:
            response = client.post(
                WRITER_URL,
                json={"topic": topic, "brief": research_brief},
                headers=_carrier()
            )
            response.raise_for_status()
            blog_post = response.json()["post"]

        print(f"\n--- Blog Post ---\n{blog_post}\n")

    print("\nDone. Check otel.log for the full trace.")


if __name__ == "__main__":
    main()
