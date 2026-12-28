"""Generic fail-closed adapter registry shared by all platform capabilities."""

from __future__ import annotations

from typing import Generic, TypeVar

from easingai_core.ports import AdapterPort
from easingai_core.types import AdapterCapability, AdapterDescriptor, AdapterStatus

AdapterT = TypeVar("AdapterT", bound=AdapterPort)


class AdapterNotFound(LookupError):
    """Raised when no matching enabled adapter exists (no silent fallback)."""


class AdapterRegistry(Generic[AdapterT]):
    """Type-safe registry preventing silent free-to-paid or cross-provider fallbacks."""

    def __init__(self, capability: AdapterCapability) -> None:
        self.capability = capability
        self._adapters: dict[str, AdapterT] = {}

    def register(self, adapter: AdapterT) -> None:
        desc = adapter.descriptor
        if desc.capability is not self.capability:
            raise ValueError(
                f"Adapter '{desc.adapter_id}' declares capability '{desc.capability.value}', "
                f"expected '{self.capability.value}'"
            )
        if desc.adapter_id in self._adapters:
            raise ValueError(f"Adapter already registered: {desc.adapter_id}")
        self._adapters[desc.adapter_id] = adapter

    def get(self, adapter_id: str) -> AdapterT:
        try:
            return self._adapters[adapter_id]
        except KeyError as exc:
            raise AdapterNotFound(
                f"No {self.capability.value} adapter registered with id '{adapter_id}'"
            ) from exc

    def select(
        self,
        adapter_id: str | None = None,
        *,
        allow_paid: bool = False,
    ) -> AdapterT:
        """Select an explicit or first available adapter, failing closed on paid policy."""
        if adapter_id is not None:
            adapter = self.get(adapter_id)
            if adapter.descriptor.paid and not allow_paid:
                raise AdapterNotFound(
                    f"Adapter '{adapter_id}' is paid and paid adapters are disabled"
                )
            if adapter.descriptor.status is not AdapterStatus.AVAILABLE:
                raise AdapterNotFound(
                    f"Adapter '{adapter_id}' is not available "
                    f"(status={adapter.descriptor.status.value})"
                )
            return adapter

        for candidate in self._adapters.values():
            desc = candidate.descriptor
            if desc.status is not AdapterStatus.AVAILABLE:
                continue
            if desc.paid and not allow_paid:
                continue
            return candidate
        raise AdapterNotFound(f"No available {self.capability.value} adapter configured")

    def list_descriptors(self) -> list[AdapterDescriptor]:
        return [self._adapters[key].descriptor for key in sorted(self._adapters)]
