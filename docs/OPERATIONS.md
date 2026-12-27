# EDIF Operations Runbook

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn edif.api:app --host 127.0.0.1 --port 8000
```

## Docker run (single-host)

```bash
docker build -t easingai-edif:local .
docker run --rm -p 127.0.0.1:8000:8000 \
  -e EDIF_ENV=production \
  -e EDIF_API_KEY="replace-with-secret" \
  -e EDIF_ALLOW_PAID_PROVIDERS=false \
  -e EDIF_MAX_DAILY_SPEND_USD=0 \
  -v "$(pwd)/data:/app/data" \
  easingai-edif:local
```

## Endpoints

- Liveness: `GET /health/live` (unauthenticated)
- Readiness: `GET /health/ready` (unauthenticated)
- Provider inventory: `GET /v1/providers`
- Search: `POST /v1/search`
- Source retrieval: `POST /v1/fetch` (TinyFish Search/Fetch must be enabled with a server-side key)
- Normalization: `POST /v1/opportunities/normalize`
- Verification & ranking analysis: `POST /v1/opportunities/analyze`
- Organization eligibility & fit scoring: `POST /v1/opportunities/score-fit`
- Command Center dual-read API: `/v1/command-center/*` including `GET /v1/command-center/digest?timezone=Asia/Kolkata&format=json|markdown` (see [COMMAND_CENTER_INTEGRATION.md](COMMAND_CENTER_INTEGRATION.md))
- Read-only policy summary: `GET /v1/policy`
- Usage & reservations: `GET /v1/usage`, `GET /v1/usage/reservations`
- Runtime metrics & circuit breakers (in-process): `GET /v1/metrics`

## Environment variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `EDIF_ENV` | `development` | Set to `production` to fail closed (HTTP 503) if `EDIF_API_KEY` is missing |
| `EDIF_API_KEY` | unset | Shared bearer token for non-health routes |
| `EDIF_ALLOW_PAID_PROVIDERS` | `false` | Deny-by-default billing guard |
| `EDIF_MAX_DAILY_SPEND_USD` | `0` | Daily UTC spend ceiling |
| `EDIF_REQUEST_TIMEOUT_SECONDS` | `10` | Upper bound for provider timeouts |
| `EDIF_LOG_LEVEL` | `INFO` | Structured JSON logger level |
| `EDIF_USAGE_DB_PATH` | `data/edif_usage.sqlite3` | Single-host SQLite spend reservation ledger |
| `EDIF_OPPORTUNITIES_DB_PATH` | `data/edif_opportunities.sqlite3` | Single-host SQLite Opportunity Command Center store |
| `EDIF_TRUSTED_SOURCE_DOMAINS` | empty | Comma-separated allowlist for per-claim `SourceTrustTier.TRUSTED` (empty = fail-closed) |
| `EDIF_OFFICIAL_DOMAINS` | empty | Comma-separated allowlist for `SourceAuthorityTier.OFFICIAL` |
| `EDIF_VERIFIED_AGGREGATOR_DOMAINS` | empty | Comma-separated allowlist for `SourceAuthorityTier.VERIFIED_AGGREGATOR` |
| `EDIF_COMMUNITY_DOMAINS` | empty | Comma-separated list for `SourceAuthorityTier.COMMUNITY` |
| `EDIF_MIN_CONFIDENCE_WITHOUT_REVIEW` | `0.7` | Minimum confidence required to skip human review |
| `EDIF_CIRCUIT_BREAKER_FAILURE_THRESHOLD` | `3` | Consecutive failures before opening a provider circuit |
| `EDIF_CIRCUIT_BREAKER_RECOVERY_SECONDS` | `60` | Cooldown before transitioning `open` → `half_open` |
| `EDIF_ENABLE_TINYFISH_SEARCH` | `false` | Explicitly enable optional TinyFish Search/Fetch adapter |
| `TINYFISH_API_KEY` | unset | Server-side TinyFish API key (never commit or expose to clients) |

## Persistence & backup / restore

Both `EDIF_USAGE_DB_PATH` and `EDIF_OPPORTUNITIES_DB_PATH` are **single-host**
durable SQLite databases. They survive process restarts, but are **not** safe
for multi-host concurrent writers (migrate to PostgreSQL/Redis before scaling
beyond one host).

Backup online safely:
```bash
sqlite3 data/edif_usage.sqlite3 ".backup data/edif_usage.backup.sqlite3"
sqlite3 data/edif_opportunities.sqlite3 ".backup data/edif_opportunities.backup.sqlite3"
```

Restore: stop the process, move the backup file into place, verify integrity
with `sqlite3 <file> "PRAGMA integrity_check;"`, restart, and verify
`/health/ready` and `/v1/command-center/export`.

## Observability & security

- Structured single-line JSON logs include `request_id`, `method`, `path`, `status_code`, and `duration_ms`. Sensitive field names (`authorization`, `api_key`, `token`, `secret`, `password`, `cookie`) are automatically redacted.
- `GET /v1/metrics` reports in-process provider request counts, errors, timeouts, latencies, costs, and HTTP status buckets.
- CI runs Ruff, mypy, `scripts/check_secrets.py`, and pytest.
- In production, keep paid providers disabled and daily spend ceiling at `0` unless explicitly authorized. Keep the API private until user/role authorization, key rotation, and abuse controls are added.

## Rollback

Revert deployment to the previous known-good commit/image while keeping prior
environment variables and SQLite backups intact. Confirm `/health/live`,
`/health/ready`, and sanitized JSON logs after restart.

## Incident response

Disable the affected provider adapter and keep paid-provider access disabled.
Capture `request_id`, `provider_id`, timestamp, and sanitized error details.
Never log authorization headers, API keys, or sensitive source payloads.
