# EasingAI Platform Architecture — Hexagonal Core, Streaming, MCP & Webhooks

- **Status:** Accepted (foundation baseline alongside TL-001)
- **Kernel package:** [`src/easingai_core/`](../src/easingai_core/)
- **Companion docs:** [ARCHITECTURE_TRACKER.md](ARCHITECTURE_TRACKER.md) · [TRUSTLENS_ARCHITECTURE.md](TRUSTLENS_ARCHITECTURE.md) · [ADR-0009](ADR/0009-hexagonal-ports-and-streaming-connectivity.md) · [ADR-0010](ADR/0010-graph-rag-tiered-ingestion-and-cost-tiers.md) · [`docs/openapi/trustlens-openapi.json`](openapi/trustlens-openapi.json)

## 1. Design Principle: Zero Vendor Lock-In

Every external dependency and internal infrastructure boundary sits behind a pure Python `Protocol` port inside [`src/easingai_core/ports.py`](../src/easingai_core/ports.py):

- **1 stable Port per capability** (23 total — including Knowledge Graph, Hybrid GraphRAG, Tiered Ingestion, and STIX 2.1 export — zero vendor SDK imports in core or product logic).
- **1 `$0` local default adapter** for fast CI, offline demos, and strict `$0` spend.
- **1 primary production choice** recommended per capability (avoiding redundant competing runtimes).
- **Explicit Free ↔ Hybrid ↔ Priced Shifting:** `EASINGAI_PROVIDER_PROFILE=free|hybrid|priced` switches `SwitchingMode` (`strict_free`, `free_first_with_cap`, `priced_preferred`) globally with auditable `SelectionDecision` records and hard per-call/daily USD caps.
- **Fail-closed `AdapterRegistry`:** missing, disabled, or unapproved paid adapters raise `AdapterNotFound` instead of silently falling back to a billable vendor.
- **Composition Root:** [`PlatformContainer`](../src/easingai_core/container.py) wires adapters strictly via environment variables (`EASINGAI_*_ADAPTER`).

## 2. Critique & Gaps Closed Upfront

Before implementing adapters, we reviewed our initial roadmap and closed these missing architecture gaps:

| Gap Identified | Why It Matters | How It Is Fixed Now |
| :--- | :--- | :--- |
| **No unified streaming contract** | Ad-hoc SSE/JSON chunks break clients and proxies | Single versioned `StreamEvent` envelope (`schema_version="1.0"`, `event_id`, `sequence`, `trace_id`, `is_terminal`), SSE `id:`/`event:`/`data:` + keepalive comments (`src/easingai_core/streaming.py`). |
| **No MCP Server / Client boundary** | External AI agents & IDEs can't discover or invoke tools safely | `McpServerPort` & `McpClientPort` with explicit `McpToolSafetyTier` (`read_only`, `analyze`, `mutating`, `hitl_gated`) and `required_roles`. |
| **No Webhook security & retry contract** | Unverified webhooks invite spoofing, replays, and blocked senders | `sign_webhook_payload` & constant-time `verify_webhook_signature` (HMAC-SHA256 + 300s timestamp skew defense); inbound returns `202 Accepted` onto `EventBusPort`; outbound stores `secret_ref` only (never raw secrets). |
| **No day-1 multi-tenancy / ActorContext** | Retrofit after DB tables exist causes painful migrations | `ActorContext` (`tenant_id`, `actor_id`, `roles`, `auth_method`, `request_id`, `trace_id`) is passed through every port contract from day one. |
| **No Idempotency / Rate Limiting ports** | Retries from webhooks/UI/agents create duplicate cases & spend | `Idempotency-Key` header in OpenAPI on mutating routes + `RateLimiterPort` abstraction. |
| **Overlapping tech wishlist** | Running 5 DBs + 4 orchestrators + 3 LLM SDKs simultaneously kills velocity | De-duplicated: **1 gateway (`LiteLLM`/OpenRouter)**, **1 OLTP (`SQLite` → `Postgres/Supabase`)**, **1 OLAP (`DuckDB` → `ClickHouse`)**, **1 telemetry pipe (`OTel` → `Langfuse`/Cloud Trace)**, **1 primary graph orchestrator (`LangGraph`)** with optional plug-ins. |
| **Hands-free voice UI unspecified** | Bolt-on voice creates messy UX and unsafe actions | First-class `SpeechIOPort` (`stream_transcribe`, `stream_synthesize`) supporting Web Speech / `faster-whisper` / Deepgram + OS-level dictation (e.g., Wispr Flow). Mutating voice commands require explicit confirmation. |
| **Prompt-injection & PII lifecycle** | Extracted OCR/STT/URL text can hijack LLM tools; legal retention matters | Extracted text treated strictly as untrusted data; `ObjectStoragePort.delete()` supports TTL/purge; secret refs only. |
| **Tamper-evident audit & schema versioning** | External consumers break silently when payloads evolve | Every event/webhook carries `schema_version`; `ReviewDecision` stays append-only alongside immutable automated assessments. |

## 3. End-to-End Platform Architecture

```mermaid
flowchart TB
  subgraph Edge["External World & Clients"]
    React["easingai React Dashboard<br/>(Triage · Graph · HITL)"]
    Voice["Hands-Free Voice UI<br/>(Web Speech / Whisper / Wispr Flow)"]
    ExtMCP["External MCP Hosts & Agents"]
    ExtHook["External Webhook Senders / Receivers"]
  end

  subgraph GW["Edge / API Gateway (Local Caddy · Prod GCP API Gateway)"]
    Gateway["TLS · Auth · Rate Limits · CORS · SSE Timeouts"]
  end

  subgraph Core["easingai-engine — Hexagonal Core (src/easingai_core/)"]
    API["FastAPI Layer (REST + SSE + NDJSON + WS + MCP)"]
    Container["PlatformContainer & AdapterRegistry (Fail-Closed)"]
    Guards["ActorContext · SpendLedger ($0) · CircuitBreaker · SSRF · HMAC"]
  end

  subgraph Products["Product Verticals (Zero Vendor Imports)"]
    SR["Signal Radar (src/edif/ today -> src/products/signal_radar/)"]
    TL["TrustLens (src/trustlens/ -> src/products/trustlens/)"]
  end

  subgraph Adapters["Swappable Adapters (1 Port = N Implementations)"]
    Models["ModelGatewayPort<br/>none | litellm | openrouter | claude/gemini/openai | ollama"]
    Data["DataConnectorPort<br/>demo-empty | tinyfish | aisa | exa | threat feeds"]
    Orch["OrchestratorPort<br/>state-machine | langgraph | google-adk | claude-sdk | openai-sdk"]
    Speech["SpeechIOPort<br/>none | faster-whisper | deepgram | web-speech"]
    Bus["EventBusPort<br/>inprocess | gcp-pubsub | redis-streams | nats"]
    OLTP["OltpRepositoryPort<br/>sqlite | postgres/supabase | sqlserver"]
    OLAP["OlapAnalyticsPort<br/>duckdb | clickhouse | bigquery"]
    Vec["VectorIndexPort<br/>none | fts5/numpy | pgvector | qdrant"]
    Obj["ObjectStoragePort<br/>local-sha256 | gcs | supabase-storage | s3"]
    Obs["TelemetryPort (OTel)<br/>json-stdout | langfuse | gcp-cloud-trace | grafana"]
    Conn["McpServer / McpClient / WebhookDispatcher"]
  end

  React & Voice & ExtMCP & ExtHook --> Gateway --> API --> Guards --> Container
  API --> SR & TL
  SR & TL --> Models & Data & Orch & Speech & Bus & OLTP & OLAP & Vec & Obj & Obs & Conn
```

## 4. Provider Swap Matrix (Env-Driven via `PlatformContainer`)

| Env Var | `$0` Default | Primary Prod Target | Optional Plug-In Adapters |
| :--- | :--- | :--- | :--- |
| `EASINGAI_MODEL_ADAPTER` | `none` | `litellm` (or `openrouter`) | `ollama`, `anthropic-sdk`, `gemini-sdk`, `openai-sdk` |
| `EASINGAI_DATA_ADAPTER` | `demo-empty` | `tinyfish`, `aisa` | `exa`, `urlhaus`, `openphish` |
| `EASINGAI_OLTP_ADAPTER` | `sqlite` | `postgres-supabase` | `cloudsql-postgres`, `sqlserver` |
| `EASINGAI_OLAP_ADAPTER` | `duckdb` | `clickhouse` | `bigquery` |
| `EASINGAI_VECTOR_ADAPTER` | `none` | `pgvector` | `sqlite-fts5`, `qdrant` (optional LangChain loaders) |
| `EASINGAI_OBJECT_ADAPTER` | `local-sha256` | `gcs` (or `supabase-storage`) | `s3` |
| `EASINGAI_EVENT_BUS_ADAPTER` | `inprocess` | `gcp-pubsub` | `redis-streams`, `nats` |
| `EASINGAI_ORCHESTRATOR_ADAPTER` | `state-machine` | `langgraph` | `google-adk`, `claude-sdk`, `openai-sdk` |
| `EASINGAI_SPEECH_ADAPTER` | `none` | `faster-whisper` / `deepgram` | `web-speech` (client-side), Wispr Flow (OS dictation) |
| `EASINGAI_TELEMETRY_ADAPTER` | `json-stdout` | `otlp` → **Langfuse** | `gcp-cloud-trace`, `grafana-tempo` |
| `EASINGAI_WEBHOOK_ADAPTER` | `local-log` | `http-hmac-retry` | `gcp-cloud-tasks` |
| `EASINGAI_AUTH_ADAPTER` | `api-key` | `oidc-jwt` (Supabase / Auth0) | `gcp-iap` |
| `EASINGAI_RATE_LIMIT_ADAPTER` | `in-memory` | `redis` | `api-gateway` |
| `EASINGAI_ALLOW_PAID_ADAPTERS` | `false` | Explicit opt-in only | Never silently bypassed |

## 5. Streaming, MCP, Webhook & Voice Standards

### Streaming-First APIs
- Every long-running endpoint exposes a sibling SSE stream (`text/event-stream`) emitting `StreamEvent` frames formatted by `format_sse()`.
- Support `Last-Event-ID` resume headers and periodic `: keepalive` comments so Cloud Run / API Gateway / Nginx proxies never drop idle streams.
- Clients that prefer non-SSE streaming may consume NDJSON (`application/x-ndjson`) via `format_ndjson()`.

### MCP Server & Client Safety Tiers
- `read_only`: list/get cases, evidence, reports, detector availability, Signal Radar search.
- `analyze`: trigger bounded investigations within `$0` spend limits.
- `mutating`: create cases or attach artifacts (requires `Idempotency-Key` + auth role).
- `hitl_gated`: reviewer overrides and escalations — **never executed autonomously** without explicit human approval context.

### Webhooks (Inbound & Outbound)
- **Headers:** `X-EasingAI-Signature-256: sha256=<hex>` and `X-EasingAI-Timestamp: <unix_epoch>`.
- **Verification:** HMAC-SHA256 over `<timestamp>.<raw_body>`, constant-time comparison, ±300s replay window.
- **Reliability:** Inbound webhooks return `202 Accepted` immediately after signature verification and enqueue onto `EventBusPort`. Outbound deliveries use bounded exponential backoff + dead-letter queue and reject non-public target IPs (SSRF guard).

### Hands-Free Voice UI
- Browser inputs accept OS-level dictation (e.g., Wispr Flow) out of the box with zero backend changes.
- Native streaming voice uses `SpeechIOPort.stream_transcribe()` emitting `transcript_partial` → `transcript_final` `StreamEvent` frames.
- Voice commands never execute `mutating` or `hitl_gated` actions silently — always display parsed intent and require confirmation.

## 6. Safe Migration Path (Zero Downtime / Zero Broken Imports)
1. **Now (TL-001 / PR #22):** `src/easingai_core/` defines all ports, types, registry, container, SSE/NDJSON helpers, and webhook HMAC helpers. `src/trustlens/models.py` freezes TL-001 schemas. `src/edif/` stays untouched and green in CI.
2. **Next (`TL-002` / `TL-003`):** Implement concrete local `$0` adapters under `src/adapters/` (`sqlite`, `local-sha256`, `duckdb`, `inprocess`, `state-machine`, `json-stdout`, `http-hmac-retry`) and mount `/v1/trustlens/*` (including SSE, webhooks, MCP manifest, and `/adapters`).
3. **Optional refactor PR:** Wrap/move existing `src/edif/` generic infra (`resilience`, `sqlite_budget`, `observability`) to conform to `easingai_core` ports and relocate Signal Radar domain modules under `src/products/signal_radar/` while keeping all existing `/v1/*` routes identical.
4. **Infra track:** Add `infra/terraform/` modules for GCP (Cloud Run, Pub/Sub, API Gateway, Artifact Registry, Secret Manager, optional Cloud SQL + ClickHouse/Langfuse hooks) behind explicit opt-in deployment docs.
