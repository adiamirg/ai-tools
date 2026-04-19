import sys


def print_traces(log_path: str = "otel.log"):
    try:
        with open(log_path, "r") as f:
            content = f.read()
    except FileNotFoundError:
        print(f"No log file at {log_path}. Run otel_server.py and main.py first.")
        return

    blocks = content.strip().split("\n\n")
    trace_blocks = [b for b in blocks if "[TRACE]" in b]

    if not trace_blocks:
        print("No traces found yet. The BatchSpanProcessor may not have flushed.")
        return

    print(f"Found {len(trace_blocks)} span(s) in {log_path}\n")
    print("=" * 60)

    # Group by trace_id
    traces: dict[str, list[str]] = {}
    for block in trace_blocks:
        trace_id = "unknown"
        for line in block.splitlines():
            if "trace_id" in line:
                trace_id = line.split("=", 1)[-1].strip()
                break
        traces.setdefault(trace_id, []).append(block)

    for trace_id, spans in traces.items():
        print(f"Trace: {trace_id}  ({len(spans)} span(s))")
        print("-" * 60)
        for block in spans:
            print(block.strip())
            print()
        print("=" * 60)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "otel.log"
    print_traces(path)
