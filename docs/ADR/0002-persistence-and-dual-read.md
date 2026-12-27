# ADR-0002: Single-Host Durable Persistence and Dual-Read State

- **Status:** Accepted
- **Context:** EDIF must enforce atomic daily spend reservations and preserve Opportunity Command Center manual edits/human approvals without provisioning paid external databases under the `$0` default guardrail.
- **Options considered:** In-memory dicts, local SQLite (`BEGIN IMMEDIATE`), managed PostgreSQL (Supabase/Neon).
- **Decision:** Use **local SQLite** for single-host deployments (`EDIF_USAGE_DB_PATH` and `EDIF_OPPORTUNITIES_DB_PATH`), separating machine-ingested snapshots from `manual_overrides_json` and append-only `review_audit` records.
- **Trade-offs:** Zero infrastructure cost and strong transactional guarantees on one host; **not** suitable for multi-host horizontal scaling, which will require migrating both stores to PostgreSQL/Redis.
