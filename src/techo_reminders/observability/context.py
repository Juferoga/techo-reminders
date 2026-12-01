import re
import secrets
import uuid
from dataclasses import dataclass

REQUEST_ID_SHAPE = re.compile(r"[A-Za-z0-9._-]{1,128}")
TRACEPARENT_SHAPE = re.compile(r"([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})(-.*)?")
SAMPLED = 0x01


@dataclass(frozen=True)
class RequestContext:
    request_id: str
    trace_id: str
    parent_id: str
    flags: int

    @property
    def traceparent(self) -> str:
        return f"00-{self.trace_id}-{self.parent_id}-{self.flags:02x}"

    def child_traceparent(self) -> str:
        return f"00-{self.trace_id}-{_random_hex(8)}-{self.flags:02x}"


def _random_hex(size: int) -> str:
    while True:
        value = secrets.token_hex(size)
        if value.strip("0"):
            return value


def _parse_traceparent(value: str | None) -> tuple[str, str, int] | None:
    match = TRACEPARENT_SHAPE.fullmatch(value or "")
    if match is None:
        return None
    version, trace_id, parent_id, flags, rest = match.groups()
    if (
        version == "ff"
        or (version == "00" and rest)
        or not trace_id.strip("0")
        or not parent_id.strip("0")
    ):
        return None
    return trace_id, parent_id, int(flags, 16) & SAMPLED


def new_context(
    request_id: str | None = None,
    traceparent: str | None = None,
) -> RequestContext:
    if not request_id or not REQUEST_ID_SHAPE.fullmatch(request_id):
        request_id = str(uuid.uuid4())
    parsed = _parse_traceparent(traceparent)
    if parsed is None:
        return RequestContext(request_id, _random_hex(16), _random_hex(8), 0)
    trace_id, parent_id, flags = parsed
    return RequestContext(request_id, trace_id, parent_id, flags)
