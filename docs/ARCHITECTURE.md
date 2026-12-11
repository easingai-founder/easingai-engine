# EDIF MVP Architecture

## Runtime flow

```text
Client -> FastAPI -> SearchService -> ProviderRegistry -> ProviderAdapter
                                      |                 |
                                      v                 v
                                  SpendLedger      Normalized evidence
                                                        |
                                                        v
                                               Signal Radar normalization
```

## Decisions

1. **Stateless first:** no database, Redis or queue until a measurable requirement justifies persistence.
2. **Adapter boundary:** all providers implement the same async search contract and publish capability/cost metadata.
3. **Fail closed on spend:** paid providers and non-zero-cost operations are rejected by default.
4. **Evidence first:** opportunity data requires at least one source URL; unknown deadline, eligibility and benefits remain null/empty.
5. **No synthetic opportunities:** the demo adapter returns no records rather than fabricated examples.
6. **Server-side credentials only:** future adapters may read secrets from deployment environment/secret manager; API responses never expose them.

## Current limitations

- Spend ledger is in-memory and process-local; it is not a durable cross-worker financial ledger.
- The demo adapter makes no network requests. An optional TinyFish Search adapter is implemented and remains disabled unless explicitly enabled with a server-side API key. It is limited to the free Search endpoint; TinyFish Fetch/Agent/Browser are not invoked. Exa, Gemini and AIsa adapters remain unimplemented pending auth, quota, billing and data-use verification.
- Normalization endpoint accepts caller-supplied records; production source verification and persistent deduplication are future work.
- Authentication/authorization is not included. Do not expose this API publicly until an auth and abuse-control layer is added.

## Provider onboarding checklist

Verify official endpoint, auth, rate limits, cost, data retention and region. Implement the adapter, declare capabilities and cost, add timeout/bounded retries/circuit breaker, test malformed responses/timeouts/quota failures/budget rejection, and document fallback and rollback.
