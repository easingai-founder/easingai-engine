# EDIF MVP Architecture

## Runtime flow

```text
Client -> FastAPI -> SearchService -> ProviderRegistry -> ProviderAdapter
             |                        |
             v                        v
        SQLiteSpendLedger <--- atomic reservation
                                      |
                                      v
                              Normalized evidence
                                                        |
                                                        v
                                               Signal Radar normalization
```

## Decisions

1. **Single-host durable usage:** API search/fetch reserve usage transactionally in SQLite before provider I/O. The default database is local `data/edif_usage.sqlite3`; SQLite is not a multi-host ledger.
2. **Adapter boundary:** all providers implement the same async search contract and publish capability/cost metadata.
3. **Fail closed on spend:** paid providers and non-zero-cost operations are rejected by default.
4. **Evidence first:** opportunity data requires at least one source URL; unknown deadline, eligibility and benefits remain null/empty.
5. **No synthetic opportunities:** the demo adapter returns no records rather than fabricated examples.
6. **Server-side credentials only:** adapters read secrets from deployment environment/secret manager; API responses never expose them.
7. **Source URL guard:** fetch endpoint rejects localhost, common internal hostnames and non-public IP literals. Keep API private; DNS-based private-address resolution is not guaranteed by this lightweight check.

## Current limitations

- SQLite reservations are durable and serialized across processes on one host; multi-host deployments still require a shared PostgreSQL/Redis ledger. Reservations are conservative and count failed upstream attempts.
- The demo adapter makes no network requests. An optional TinyFish Search/Fetch adapter is implemented and remains disabled unless explicitly enabled with a server-side API key. Only the published free Search and Fetch endpoints are used; wallet-metered Agent/Browser operations are not invoked. Exa, Gemini and AIsa adapters remain unimplemented pending auth, quota, billing and data-use verification.
- Normalization endpoint accepts caller-supplied records; production source verification and persistent deduplication are future work.
- Optional bearer-token authentication is supported with `EDIF_API_KEY`; production mode fails closed when the key is missing. This is a single shared service token, not user/role authorization. Add identity, roles, rotation and abuse controls before public multi-user exposure.

## Provider onboarding checklist

Verify official endpoint, auth, rate limits, cost, data retention and region. Implement the adapter, declare capabilities and cost, add timeout/bounded retries/circuit breaker, test malformed responses/timeouts/quota failures/budget rejection, and document fallback and rollback.
