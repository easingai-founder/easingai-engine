# ADR-0003: Provider Abstraction and Deny-by-Default Zero Spend

- **Status:** Accepted
- **Context:** External search/fetch/LLM providers have changing pricing, quotas, and rate limits. Accidental paid calls violate the `$0` default policy.
- **Options considered:** Direct vendor SDK calls inside Signal Radar, or a typed `ProviderAdapter` protocol with pre-I/O reservation.
- **Decision:** Route all external provider calls through `ProviderRegistry` + `UsageLedger.reserve()`. Default `EDIF_ALLOW_PAID_PROVIDERS=false` and `EDIF_MAX_DAILY_SPEND_USD=0`. Reservations occur *before* network I/O and remain conservatively consumed on timeout/failure.
- **Trade-offs:** Small adapter boilerplate and occasional conservative counting on failed requests; eliminates silent free-to-paid fallback and decouples Signal Radar from vendor APIs.
