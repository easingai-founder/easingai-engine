"""Structured JSON logging and thread-safe provider/route metrics (EDIF-007)."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock
from typing import Any

REDACTED_KEYS: frozenset[str] = frozenset(
    {
        "authorization",
        "api_key",
        "apikey",
        "token",
        "secret",
        "password",
        "cookie",
        "set-cookie",
        "x-api-key",
    }
)


def sanitize_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Redact known sensitive keys before emitting structured logs."""
    sanitized: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in REDACTED_KEYS:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = value
    return sanitized


class JsonLogFormatter(logging.Formatter):
    """Single-line JSON log formatter safe for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "structured_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(sanitize_fields(extra_fields))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=True)


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    **fields: Any,
) -> None:
    """Emit a structured log event with sensitive-field redaction."""
    logger.log(
        level,
        event,
        extra={"structured_fields": {"event": event, **sanitize_fields(fields)}},
    )


@dataclass(slots=True)
class ProviderMetric:
    requests: int = 0
    errors: int = 0
    timeouts: int = 0
    total_latency_ms: float = 0.0
    last_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    total_cost_usd: float = 0.0

    def to_dict(self) -> dict[str, float | int]:
        avg_latency = (
            self.total_latency_ms / self.requests if self.requests > 0 else 0.0
        )
        return {
            "requests": self.requests,
            "errors": self.errors,
            "timeouts": self.timeouts,
            "avg_latency_ms": round(avg_latency, 3),
            "last_latency_ms": round(self.last_latency_ms, 3),
            "max_latency_ms": round(self.max_latency_ms, 3),
            "total_cost_usd": round(self.total_cost_usd, 8),
        }


class MetricsRegistry:
    """Thread-safe in-process metrics for providers and HTTP routes."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._providers: dict[str, ProviderMetric] = {}
        self._routes: dict[str, dict[str, int]] = {}

    def record_provider_call(
        self,
        provider_id: str,
        *,
        latency_ms: float,
        cost_usd: float = 0.0,
        error: bool = False,
        timeout: bool = False,
    ) -> None:
        safe_latency = max(0.0, latency_ms)
        with self._lock:
            metric = self._providers.setdefault(provider_id, ProviderMetric())
            metric.requests += 1
            if error:
                metric.errors += 1
            if timeout:
                metric.timeouts += 1
            metric.total_latency_ms += safe_latency
            metric.last_latency_ms = safe_latency
            metric.max_latency_ms = max(metric.max_latency_ms, safe_latency)
            metric.total_cost_usd += max(0.0, cost_usd)

    def record_http_request(self, method: str, path: str, status_code: int) -> None:
        key = f"{method.upper()} {path}"
        status_bucket = f"{status_code // 100}xx"
        with self._lock:
            counts = self._routes.setdefault(key, {"total": 0})
            counts["total"] = counts.get("total", 0) + 1
            counts[status_bucket] = counts.get(status_bucket, 0) + 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "scope": "in_process",
                "generated_at_utc": datetime.now(UTC).isoformat(),
                "providers": {
                    provider_id: metric.to_dict()
                    for provider_id, metric in sorted(self._providers.items())
                },
                "routes": {
                    route: dict(sorted(counts.items()))
                    for route, counts in sorted(self._routes.items())
                },
            }

    def reset(self) -> None:
        with self._lock:
            self._providers.clear()
            self._routes.clear()
