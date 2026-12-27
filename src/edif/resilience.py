"""Per-provider circuit breaker for fault isolation and safe fallback."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from threading import Lock


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    """Raised when a provider circuit breaker is open and rejecting calls."""


@dataclass
class _ProviderCircuit:
    state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0
    opened_at: float | None = None
    total_trips: int = 0
    last_error_at: float | None = None


@dataclass
class CircuitBreakerRegistry:
    """Thread-safe per-provider circuit breakers with clock injection for tests."""

    failure_threshold: int = 3
    recovery_seconds: float = 60.0
    time_fn: Callable[[], float] = time.monotonic
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)
    _circuits: dict[str, _ProviderCircuit] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        if self.recovery_seconds <= 0:
            raise ValueError("recovery_seconds must be positive")

    def allow_request(self, provider_id: str) -> bool:
        """Return True if a call may proceed; transitions OPEN -> HALF_OPEN after cooldown."""
        now = self.time_fn()
        with self._lock:
            circuit = self._circuits.setdefault(provider_id, _ProviderCircuit())
            if circuit.state is CircuitState.OPEN:
                if (
                    circuit.opened_at is not None
                    and (now - circuit.opened_at) >= self.recovery_seconds
                ):
                    circuit.state = CircuitState.HALF_OPEN
                    return True
                return False
            return True

    def record_success(self, provider_id: str) -> None:
        with self._lock:
            circuit = self._circuits.setdefault(provider_id, _ProviderCircuit())
            circuit.consecutive_failures = 0
            circuit.opened_at = None
            circuit.state = CircuitState.CLOSED

    def record_failure(self, provider_id: str) -> CircuitState:
        now = self.time_fn()
        with self._lock:
            circuit = self._circuits.setdefault(provider_id, _ProviderCircuit())
            circuit.consecutive_failures += 1
            circuit.last_error_at = now
            if (
                circuit.state is CircuitState.HALF_OPEN
                or circuit.consecutive_failures >= self.failure_threshold
            ):
                circuit.state = CircuitState.OPEN
                circuit.opened_at = now
                circuit.total_trips += 1
            return circuit.state

    def state_of(self, provider_id: str) -> CircuitState:
        now = self.time_fn()
        with self._lock:
            circuit = self._circuits.get(provider_id)
            if circuit is None:
                return CircuitState.CLOSED
            if (
                circuit.state is CircuitState.OPEN
                and circuit.opened_at is not None
                and (now - circuit.opened_at) >= self.recovery_seconds
            ):
                return CircuitState.HALF_OPEN
            return circuit.state

    def snapshot(self) -> dict[str, dict[str, object]]:
        now = self.time_fn()
        with self._lock:
            result: dict[str, dict[str, object]] = {}
            for provider_id in sorted(self._circuits):
                circuit = self._circuits[provider_id]
                effective_state = circuit.state
                if (
                    circuit.state is CircuitState.OPEN
                    and circuit.opened_at is not None
                    and (now - circuit.opened_at) >= self.recovery_seconds
                ):
                    effective_state = CircuitState.HALF_OPEN
                result[provider_id] = {
                    "state": effective_state.value,
                    "consecutive_failures": circuit.consecutive_failures,
                    "total_trips": circuit.total_trips,
                }
            return result
