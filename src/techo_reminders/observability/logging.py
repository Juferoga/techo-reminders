import json
import sys
from typing import TextIO


def log_http_request(
    request_id: str,
    method: str,
    route: str,
    status: int,
    duration_ms: float,
    stream: TextIO | None = None,
) -> None:
    target = sys.stdout if stream is None else stream
    record = {
        "requestId": request_id,
        "method": method,
        "route": route,
        "status": status,
        "durationMs": round(duration_ms, 2),
    }
    target.write(json.dumps(record, separators=(",", ":")) + "\n")
    target.flush()
