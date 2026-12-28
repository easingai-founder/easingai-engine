"""Unified SSE and NDJSON serialization helpers for streaming-first APIs."""

from __future__ import annotations

import json

from easingai_core.types import StreamEvent


def format_sse(event: StreamEvent, *, retry_ms: int | None = None) -> str:
    """Serialize a StreamEvent as a spec-compliant Server-Sent Events frame."""
    lines: list[str] = []
    if retry_ms is not None:
        if retry_ms < 0:
            raise ValueError("retry_ms must be non-negative")
        lines.append(f"retry: {retry_ms}")
    lines.append(f"id: {event.event_id}")
    lines.append(f"event: {event.event_type.value}")
    payload = json.dumps(event.model_dump(mode="json"), separators=(",", ":"), sort_keys=True)
    lines.append(f"data: {payload}")
    return "\n".join(lines) + "\n\n"


def format_sse_comment(comment: str = "keepalive") -> str:
    """Serialize an SSE keepalive comment line to prevent proxy idle timeouts."""
    safe = comment.replace("\r", " ").replace("\n", " ").strip()
    return f": {safe}\n\n"


def format_ndjson(event: StreamEvent) -> str:
    """Serialize a StreamEvent as a single newline-delimited JSON record."""
    return json.dumps(event.model_dump(mode="json"), separators=(",", ":"), sort_keys=True) + "\n"
