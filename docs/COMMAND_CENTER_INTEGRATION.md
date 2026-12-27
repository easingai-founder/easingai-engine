# Opportunity Command Center Integration Guide (EDIF-006)

> **Status:** Backend contract and dual-read store implemented in `easingai-engine`.  
> **Pending external input:** Exact Lovable Opportunity Command Center source code and `localStorage` JSON schema to write the client-side field mapper.

## Integration principles
1. **No UI rewrite:** Keep the existing Lovable Opportunity Command Center UI.
2. **Zero data loss:** Existing seeded and user-created `localStorage` records are imported with `source_origin="localstorage_migration"`.
3. **Human edits win:** Re-ingesting API discoveries updates machine snapshots, verification results, and ranking explanations **without** overwriting `manual_overrides` or an existing `review_state`.
4. **Timezone-aware dates:** Do not use hardcoded `DEMO_TODAY` constants. Pass an IANA timezone (e.g. `Asia/Kolkata`, default `UTC`) so the API returns both `evaluated_at_utc` and `evaluated_date_local`.

## Endpoints (all require `Authorization: Bearer <EDIF_API_KEY>` when configured)
| Method | Path | Purpose |
| :--- | :--- | :--- |
| `POST` | `/v1/command-center/ingest` | Analyze and upsert discovered or `localStorage`-migrated records while preserving manual overrides and review state. |
| `GET` | `/v1/command-center/opportunities` | List dual-read opportunities (`review_state`, `source_origin`, `only_review_required`, `timezone`, `limit`). |
| `POST` | `/v1/command-center/opportunities/{opportunity_key}/review` | Record `pending` / `approved` / `rejected` / `needs_edit`, reviewer, note, and optional `manual_overrides`. |
| `GET` | `/v1/command-center/opportunities/{opportunity_key}/reviews` | Retrieve append-only review audit history for an opportunity. |
| `GET` | `/v1/command-center/export` | Export full dual-read snapshot (`schema_version: "1.0"`) for backup, verification, or rollback. |

### Allowed `manual_overrides` fields
`title`, `organizer`, `category`, `geography`, `eligibility`, `benefits`, `deadline`, `notes` (stored in `metadata.manual_notes`). Status/verification fields cannot be overridden through this dictionary so evidence integrity stays auditable.

## Dual-read migration & rollback plan
1. **Snapshot:** Export existing browser `localStorage` records to a local JSON backup before enabling writes.
2. **Dry-run import:** Map records to `Opportunity` payloads (keeping unknown fields `null`/`[]`) and send to `POST /v1/command-center/ingest` with `source_origin: "localstorage_migration"`.
3. **Dual-read phase:** Render API-backed opportunities alongside existing `localStorage` state and verify counts, deadlines, and manual notes match.
4. **Review cutover:** Route approval/rejection actions to `POST /v1/command-center/opportunities/{key}/review`.
5. **Rollback:** Because the browser's original `localStorage` backup is never deleted during migration, reverting means disabling the API feature flag in the frontend and restoring from `GET /v1/command-center/export` if server-side state needs inspection.
