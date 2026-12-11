# EDIF Operations Runbook

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn edif.api:app --host 127.0.0.1 --port 8000
```

## Health checks

- Liveness: `GET /health/live`
- Readiness: `GET /health/ready`
- Provider inventory: `GET /v1/providers`
- Usage: `GET /v1/usage`\n- Source retrieval: `POST /v1/fetch` (TinyFish Search/Fetch must be enabled with a server-side key)

The usage ledger is process-local and resets on restart. Paid providers remain disabled by default.

## Deployment safety

Use `EDIF_API_KEY` as a server-side secret. In production, non-health routes return 503 if it is missing; when configured, all non-health routes require `Authorization: Bearer <key>`. This is a shared service token, not user/role authorization, so keep the API private until stronger identity and abuse controls exist. Configure TinyFish keys through the host secret facility only. Keep paid providers disabled and daily ceiling at zero. Verify CI and health endpoints before exposing routes. Never put vendor keys in frontend variables or repository files.

## Rollback

Revert deployment to the previous known-good commit. Keep previous environment configuration. Confirm health and review sanitized logs. The MVP is stateless, so no database migration or data restore is required.

## Incident response

Disable the affected provider adapter. Keep paid-provider access disabled. Capture request ID, provider ID, timestamp and sanitized error details. Never log authorization headers, API keys or sensitive source payloads.
