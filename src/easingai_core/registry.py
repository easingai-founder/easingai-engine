"""Generic fail-closed adapter registry with free-vs-priced switching policies."""

from __future__ import annotations

from typing import Generic, TypeVar

from easingai_core.ports import AdapterPort
from easingai_core.types import (
    AdapterCapability,
    AdapterDescriptor,
    AdapterStatus,
    PricingTier,
    SelectionDecision,
    SwitchingMode,
)

AdapterT = TypeVar("AdapterT", bound=AdapterPort)

_TIER_FREE_FIRST_ORDER: dict[PricingTier, int] = {
    PricingTier.SELF_HOSTED: 0,
    PricingTier.FREE: 1,
    PricingTier.FREEMIUM: 2,
    PricingTier.PAID: 3,
}

_TIER_PRICED_FIRST_ORDER: dict[PricingTier, int] = {
    PricingTier.PAID: 0,
    PricingTier.FREEMIUM: 1,
    PricingTier.SELF_HOSTED: 2,
    PricingTier.FREE: 3,
}


class AdapterNotFound(LookupError):
    """Raised when no matching eligible adapter exists (no silent fallback)."""


class AdapterRegistry(Generic[AdapterT]):
    """Type-safe registry enforcing explicit free-vs-priced provider shifting."""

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

    def _is_within_budget(
        self,
        desc: AdapterDescriptor,
        *,
        allow_paid: bool,
        switching_mode: SwitchingMode,
        max_call_cost_usd: float | None,
        remaining_daily_budget_usd: float | None,
    ) -> tuple[bool, bool, str | None]:
        """Return ``(allowed, budget_capped, rejection_reason)``."""
        if not desc.is_billable:
            return True, False, None
        if switching_mode is SwitchingMode.STRICT_FREE:
            return False, False, "strict_free mode rejects paid/billable adapters"
        if not allow_paid:
            return False, False, "paid adapters are disabled"
        cost = desc.effective_cost_usd
        if max_call_cost_usd is not None and cost > max_call_cost_usd:
            return (
                False,
                True,
                f"call cost ${cost:.4f} exceeds per-call cap ${max_call_cost_usd:.4f}",
            )
        if remaining_daily_budget_usd is not None and cost > remaining_daily_budget_usd:
            return (
                False,
                True,
                f"call cost ${cost:.4f} exceeds remaining daily budget ${remaining_daily_budget_usd:.4f}",
            )
        return True, False, None

    def resolve(
        self,
        adapter_id: str | None = None,
        *,
        switching_mode: SwitchingMode = SwitchingMode.STRICT_FREE,
        allow_paid: bool = False,
        max_call_cost_usd: float | None = None,
        remaining_daily_budget_usd: float | None = None,
        allow_downgrade_from_preferred: bool = True,
    ) -> tuple[AdapterT, SelectionDecision]:
        """Select an adapter under explicit cost-tier policy and return an audit decision."""
        if adapter_id is not None:
            preferred = self.get(adapter_id)
            pref_desc = preferred.descriptor
            if pref_desc.status is not AdapterStatus.AVAILABLE:
                if not allow_downgrade_from_preferred:
                    raise AdapterNotFound(
                        f"Adapter '{adapter_id}' is not available (status={pref_desc.status.value})"
                    )
                fallback, decision = self._pick_best(
                    switching_mode=switching_mode,
                    allow_paid=allow_paid,
                    max_call_cost_usd=max_call_cost_usd,
                    remaining_daily_budget_usd=remaining_daily_budget_usd,
                    exclude_id=adapter_id,
                    switched_from=adapter_id,
                    reason_prefix=f"preferred '{adapter_id}' unavailable ({pref_desc.status.value})",
                )
                return fallback, decision

            allowed, capped, reason = self._is_within_budget(
                pref_desc,
                allow_paid=allow_paid,
                switching_mode=switching_mode,
                max_call_cost_usd=max_call_cost_usd,
                remaining_daily_budget_usd=remaining_daily_budget_usd,
            )
            if allowed:
                return preferred, SelectionDecision(
                    capability=self.capability,
                    selected_adapter_id=pref_desc.adapter_id,
                    pricing_tier=pref_desc.effective_pricing_tier,
                    switching_mode=switching_mode,
                    estimated_cost_usd=pref_desc.effective_cost_usd,
                    reason="explicit preferred adapter selected",
                )
            if not allow_downgrade_from_preferred:
                raise AdapterNotFound(f"Adapter '{adapter_id}' rejected: {reason}")
            fallback, decision = self._pick_best(
                switching_mode=switching_mode,
                allow_paid=allow_paid,
                max_call_cost_usd=max_call_cost_usd,
                remaining_daily_budget_usd=remaining_daily_budget_usd,
                exclude_id=adapter_id,
                switched_from=adapter_id,
                budget_capped=capped,
                reason_prefix=f"preferred '{adapter_id}' blocked ({reason})",
            )
            return fallback, decision

        return self._pick_best(
            switching_mode=switching_mode,
            allow_paid=allow_paid,
            max_call_cost_usd=max_call_cost_usd,
            remaining_daily_budget_usd=remaining_daily_budget_usd,
        )

    def _pick_best(
        self,
        *,
        switching_mode: SwitchingMode,
        allow_paid: bool,
        max_call_cost_usd: float | None,
        remaining_daily_budget_usd: float | None,
        exclude_id: str | None = None,
        switched_from: str | None = None,
        budget_capped: bool = False,
        reason_prefix: str | None = None,
    ) -> tuple[AdapterT, SelectionDecision]:
        tier_order = (
            _TIER_PRICED_FIRST_ORDER
            if switching_mode is SwitchingMode.PRICED_PREFERRED
            else _TIER_FREE_FIRST_ORDER
        )
        candidates: list[AdapterT] = []
        any_capped = budget_capped
        for key, candidate in self._adapters.items():
            if exclude_id is not None and key == exclude_id:
                continue
            desc = candidate.descriptor
            if desc.status is not AdapterStatus.AVAILABLE:
                continue
            allowed, capped, _ = self._is_within_budget(
                desc,
                allow_paid=allow_paid,
                switching_mode=switching_mode,
                max_call_cost_usd=max_call_cost_usd,
                remaining_daily_budget_usd=remaining_daily_budget_usd,
            )
            if not allowed:
                any_capped = any_capped or capped
                continue
            candidates.append(candidate)

        if not candidates:
            raise AdapterNotFound(
                f"No eligible {self.capability.value} adapter under mode='{switching_mode.value}'"
            )

        candidates.sort(
            key=lambda item: (
                tier_order[item.descriptor.effective_pricing_tier],
                item.descriptor.effective_cost_usd,
                item.descriptor.adapter_id,
            )
        )
        chosen = candidates[0]
        chosen_desc = chosen.descriptor
        base_reason = f"selected by {switching_mode.value} policy"
        if switching_mode is SwitchingMode.FREE_FIRST_WITH_CAP and chosen_desc.is_billable:
            base_reason = "no free adapter available; shifted to paid adapter within budget cap"
        reason = f"{reason_prefix}; {base_reason}" if reason_prefix else base_reason
        return chosen, SelectionDecision(
            capability=self.capability,
            selected_adapter_id=chosen_desc.adapter_id,
            pricing_tier=chosen_desc.effective_pricing_tier,
            switching_mode=switching_mode,
            estimated_cost_usd=chosen_desc.effective_cost_usd,
            reason=reason,
            switched_from=switched_from,
            budget_capped=any_capped,
        )

    def select(
        self,
        adapter_id: str | None = None,
        *,
        allow_paid: bool = False,
    ) -> AdapterT:
        """Backwards-compatible strict selector failing closed on paid or unavailable ids."""
        mode = SwitchingMode.FREE_FIRST_WITH_CAP if allow_paid else SwitchingMode.STRICT_FREE
        adapter, _ = self.resolve(
            adapter_id,
            switching_mode=mode,
            allow_paid=allow_paid,
            allow_downgrade_from_preferred=False,
        )
        return adapter

    def list_descriptors(self) -> list[AdapterDescriptor]:
        return [self._adapters[key].descriptor for key in sorted(self._adapters)]
