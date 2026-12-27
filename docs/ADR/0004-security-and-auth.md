# ADR-0004: API Security, Source URL Guards, and Secret Redaction

- **Status:** Accepted (MVP baseline — user/role auth deferred before public multi-user launch)
- **Context:** EDIF handles external URLs, optional vendor secrets, and internal review operations.
- **Decision:**
  1. Require server-side `EDIF_API_KEY` bearer token on all non-health routes in production (`EDIF_ENV=production` fails closed with HTTP `503` if unset). Compare tokens with `hmac.compare_digest`.
  2. Reject `localhost`, internal host suffixes (`.local`, `.internal`, `.test`), and non-global IP literals in `/v1/fetch`.
  3. Redact sensitive keys (`authorization`, `api_key`, `token`, `secret`, `password`, `cookie`) in structured JSON logs.
  4. Validate `X-Request-ID` against a strict safe regex to prevent log injection.
  5. Enforce secret pattern scanning (`scripts/check_secrets.py`) in CI.
- **Trade-offs:** Single shared service token is acceptable only for private service-to-service traffic; DNS-rebinding SSRF mitigation and per-user RBAC/rotation are required before public multi-user exposure.
