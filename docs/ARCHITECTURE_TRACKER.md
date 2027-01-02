# EasingAI Master Architecture & Execution Tracker

Single living checklist tracking **all 23 vendor-agnostic ports**, **free vs. priced provider switching**, **connectivity (SSE / MCP / Webhooks / Voice)**, **GraphRAG & tiered ingestion**, **product roadmaps**, and **open work across both repositories** so nothing gets missed.

> **Last updated:** 2026-12-29 · **Default profile:** `EASINGAI_PROVIDER_PROFILE=free` (`$0.00/day`, `strict_free`, `allow_paid_adapters=false`)

---

## 1. Free ↔ Hybrid ↔ Priced Switching Control

| Profile (`EASINGAI_PROVIDER_PROFILE`) | `SwitchingMode` | Behavior | Requires `EASINGAI_ALLOW_PAID_ADAPTERS=true`? |
| :--- | :--- | :--- | :--- |
| **`free`** *(default)* | `strict_free` | Uses `self_hosted` / `free` / zero-cost `freemium` only. Blocks **all** paid adapters even if explicitly requested by ID. | No (`$0.00` enforced) |
| **`hybrid`** | `free_first_with_cap` | Prefers free/self-hosted first; shifts to paid **only** if no non-paid adapter is available **and** cost fits per-call + remaining daily caps. | **Yes** (+ `MAX_DAILY_SPEND_USD` > 0) |
| **`priced`** | `priced_preferred` | Prefers paid adapters for maximum capability; automatically downgrades back to free/self-hosted if caps are exceeded or disabled. | **Yes** (+ caps) |

Live audit endpoint contract: `GET /v1/trustlens/providers/pricing-policy` (and `SelectionDecision` emitted per resolution).

---

## 2. All 23 Hexagonal Ports & Adapter Matrix (`src/easingai_core/ports.py`)

| # | Port | Env Override | Contract Status | Free / Self-Hosted Default | Freemium / Free-Tier Cloud | Priced / Enterprise Options | Runtime Adapter Built? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `ModelGatewayPort` | `EASINGAI_MODEL_ADAPTER` | Done | `none`, Ollama | OpenRouter free models, Gemini free tier | LiteLLM / OpenRouter paid, Claude / Gemini / OpenAI SDKs | Planned |
| 2 | `DataConnectorPort` | `EASINGAI_DATA_ADAPTER` | Done | `demo-empty` | TinyFish free Search/Fetch, Meta Ad Library (`TL-017`), IG Graph (`TL-018`), URLhaus/OpenPhish | AIsa (`EDIF-002`), Exa, VirusTotal | Partial (`src/edif/providers/tinyfish.py`, `empty.py`) |
| 3 | `OltpRepositoryPort` | `EASINGAI_OLTP_ADAPTER` | Done | `sqlite` | Supabase Postgres free tier | Cloud SQL Postgres, SQL Server | Partial (`src/edif/opportunity_store.py`) |
| 4 | `OlapAnalyticsPort` | `EASINGAI_OLAP_ADAPTER` | Done | `duckdb` (Parquet) | — | ClickHouse, BigQuery | Planned |
| 5 | `VectorIndexPort` | `EASINGAI_VECTOR_ADAPTER` | Done | `none`, SQLite FTS5 / numpy | Supabase `pgvector`, Qdrant free tier | Managed Qdrant / Neo4j Vector | Planned |
| 6 | `GraphStorePort` | `EASINGAI_GRAPH_ADAPTER` | Done | `sqlite-graph` / NetworkX / Kùzu | Neo4j AuraDB Free, Postgres + Apache AGE | Neo4j Aura Pro / Enterprise | Planned |
| 7 | `EmbeddingPort` | `EASINGAI_EMBEDDING_ADAPTER` | Done | `none`, `fastembed` (local CPU) | Gemini embeddings free tier | OpenAI / Voyage / Cohere | Planned |
| 8 | `RerankerPort` | `EASINGAI_RERANKER_ADAPTER` | Done | `rrf-only` (pure Python), FlashRank/BGE CPU | — | Cohere Rerank, Jina Rerank | Planned |
| 9 | `DocumentParserPort` | `EASINGAI_PARSER_ADAPTER` | Done | `native` (text/HTML) | Docling (self-hosted OSS) | Unstructured API, Document AI | Planned |
| 10 | `AgentMemoryPort` | `EASINGAI_MEMORY_ADAPTER` | Done | `in-memory`, SQLite | Neo4j Agent Memory (OSS/Aura Free) | Hosted memory service | Planned |
| 11 | `IngestPipelinePort` | `EASINGAI_INGEST_ADAPTER` | Done | `local-tiered` (SHA-256 + pHash + outbox) | Supabase Storage presigned | GCS/S3 + Pub/Sub + Kafka | Planned (`TL-002`+) |
| 12 | `ThreatIntelExportPort` | `EASINGAI_INTEL_EXPORT_ADAPTER` | Done | `stix-json` (STIX 2.1) | C2PA verifier (OSS) | TAXII 2.1 server push, MISP/OpenCTI | Planned |
| 13 | `ObjectStoragePort` | `EASINGAI_OBJECT_ADAPTER` | Done | `local-sha256` | Supabase Storage free tier | GCS, S3 | Planned (`TL-002`) |
| 14 | `EventBusPort` | `EASINGAI_EVENT_BUS_ADAPTER` | Done | `inprocess` asyncio queue | Redis Streams (self-hosted), NATS | GCP Pub/Sub, Kafka | Planned |
| 15 | `OrchestratorPort` | `EASINGAI_ORCHESTRATOR_ADAPTER` | Done | `state-machine` (bounded) | LangGraph OSS (self-hosted) | Google ADK, Claude Agent SDK, OpenAI Agents SDK | Planned (`TL-009`) |
| 16 | `SpeechIOPort` | `EASINGAI_SPEECH_ADAPTER` | Done | `none`, Web Speech API, `faster-whisper` CPU, Wispr Flow (OS dictation) | — | Deepgram, Whisper API, ElevenLabs TTS | Planned (`TL-006` + UI) |
| 17 | `TelemetryPort` | `EASINGAI_TELEMETRY_ADAPTER` | Done | `json-stdout` | Langfuse OSS (self-hosted), OTel Collector | Langfuse Cloud, GCP Cloud Trace, Grafana Cloud | Partial (`src/edif/observability.py`) |
| 18 | `ModalityDetectorPort` | Registry per modality | Done | CPU heuristics (`text_url`, `financial_scam`, metadata) | Optional OSS ML extras | GPU/API deepfake classifiers | Planned (`TL-004`–`TL-007`, `TL-019`) |
| 19 | `WebhookDispatcherPort` | `EASINGAI_WEBHOOK_ADAPTER` | Done | `local-log` + HMAC helper | `http-hmac-retry` | Cloud Tasks / SQS + DLQ | Helper done (`src/easingai_core/webhooks.py`) |
| 20 | `McpServerPort` | Built-in router | Done | `/v1/trustlens/mcp/tools` manifest | FastMCP / stdio / Streamable HTTP | Managed remote MCP gateway | Contract done |
| 21 | `McpClientPort` | Registry per server | Done | Disabled by default | Local/OSS MCP servers | AIsa / external threat-intel MCPs | Contract done |
| 22 | `AuthProviderPort` | `EASINGAI_AUTH_ADAPTER` | Done | `api-key` (`EDIF_API_KEY`) | Supabase Auth / Auth0 free tier | Enterprise OIDC / SSO / GCP IAP | Partial (`src/edif/api.py`) |
| 23 | `RateLimiterPort` | `EASINGAI_RATE_LIMIT_ADAPTER` | Done | `in-memory` token bucket | Redis (self-hosted) | GCP API Gateway / Cloud Armor | Planned |

---

## 3. Connectivity & API Contract Surface (`docs/openapi/trustlens-openapi.json`)

- [x] Core cases, artifacts, status, evidence, graph, reports (JSON/MD), HITL reviews (`TL-001`, merged #22)
- [x] Live SSE / NDJSON streaming: `GET /v1/trustlens/cases/{case_id}/stream` with `Last-Event-ID` + `: keepalive` (contract merged #22)
- [x] MCP tool discovery with safety tiers (`read_only`, `analyze`, `mutating`, `hitl_gated`): `GET /v1/trustlens/mcp/tools` (contract merged #22)
- [x] Outbound & signed inbound webhooks (HMAC-SHA256, ±300s skew, `202 Accepted`): `/v1/trustlens/webhooks/*` (contract merged #22)
- [x] Adapter discovery: `GET /v1/trustlens/adapters` (contract merged #22)
- [x] `Idempotency-Key` headers on mutating endpoints (contract merged #22)
- [x] Free-vs-priced policy introspection: `GET /v1/trustlens/providers/pricing-policy` (added in ADR-0010 PR)
- [x] Presigned direct media upload negotiation: `POST /v1/trustlens/cases/{case_id}/artifacts/upload-url` (added in ADR-0010 PR)
- [x] STIX 2.1 threat-intel bundle export: `GET /v1/trustlens/cases/{case_id}/export/stix` (added in ADR-0010 PR)
- [ ] Live FastAPI handlers mounted onto `src/edif/api.py` (`TL-002`+)
- [ ] WebSocket / WebRTC endpoint for bidirectional hands-free voice streaming
- [ ] A2A (Agent-to-Agent) task card endpoint (future)

---

## 4. Cross-Repo Issue & PR Tracker

### Completed & Merged (Updated 2027-01-02)
- `easingai#7` — Unified TrustLens roadmap (`docs/TRUSTLENS_ROADMAP.md`)
- `easingai#9` — Meta API & pre-investment scam intake strategy (`TL-017`–`TL-020`)
- `easingai#10` — Automated PR Gate workflow (secrets, markdown links, PR overlap)
- `easingai-engine#21` — Backend TrustLens roadmap
- `easingai-engine#22` — `TL-001` (`#10`) architecture, ADRs `0005`–`0009`, `src/easingai_core/`, `src/trustlens/models.py`, OpenAPI 3.1 `v0.2.0`
- `easingai-engine#26` — Meta API strategy & investment scam pack links
- `easingai-engine#28` — ADR-0010, 23 hexagonal ports, `free|hybrid|priced` switching, bi-temporal graph interval checks, `ARCHITECTURE_TRACKER.md`
- `easingai-engine#29` — CI hygiene, OpenAPI drift, roadmap contract & PR overlap gates
- `easingai-engine#30` — Fail-closed DNS preflight on `/v1/fetch` (with clean `_resolve_host_addresses()` mock helper + `::ffff:127.0.0.1` test)
- `easingai-engine#31` — `TL-019` offline financial scam indicator rules + unverified regulatory claim extraction

### Open PRs
- `easingai-engine#32` *(in review)* — `feat(trustlens): align roadmap contract fields and add TL-003 detector registry`
- `easingai-engine#9` *(draft, held)* — `fix(config): validate source trust domain hostnames` (byte-identical `src/edif/config.py` patch `80909b7b12a1` with `#27`; CI fails on leading-dot test)
- `easingai-engine#27` *(draft, held)* — `fix: validate operator trust-domain configuration` (byte-identical with `#9`; CI fails on leading-dot + IPv4 literal tests)

### Superseded Remote Branches (Safe to Prune After Review)
- `easingai-engine`: `feat/tl019-regulatory-claim-extraction-20270102` (superseded by merged `#31`)

### Open Issues — `easingai-founder/easingai-engine`
- **EDIF:** `#2` (`EDIF-002` AIsa audit), `#6` (`EDIF-006` Signal Radar + Command Center)
- **Core / Ingestion:** `#11` (`TL-002` store & SHA-256), `#12` (`TL-003` registry in `#32` + SSRF redirect-pinning guard)
- **Detectors & Sources:** `#13` (`TL-004` text/URL/IOC), `#14` (`TL-005` image/OCR), `#15` (`TL-006` audio/STT), `#16` (`TL-007` video/A-V), `#23` (`TL-017` Meta Ad Library API), `#24` (`TL-018` IG Graph API), `#25` (`TL-019` baseline merged `#31`; official registry adapter next)
- **Correlation, Agents, HITL & Evals:** `#17` (`TL-008` correlation/scoring), `#18` (`TL-009` orchestrator/reports), `#19` (`TL-010` HITL review API), `#20` (`TL-011` benchmarks/hardening/model cards)

### Open Issues — `easingai-founder/easingai`
- `#2` (`TL-012` React/Vite/TS/Tailwind scaffold & typed OpenAPI client)
- `#3` (`TL-013` submission, upload & triage queue UI)
- `#4` (`TL-014` evidence traceability, correlation graph & report UI)
- `#5` (`TL-015` HITL review console & override history)
- `#8` (`TL-020` Pre-Investment Quick-Check & Meta/IG Monitor UI)
- `#6` (`TL-016` Docker Compose demo, synthetic pack & walkthrough)

### Planned Infrastructure & GA Productization Track (`M9`–`M11` / `TL-M6`)
- [ ] `infra/docker-compose.yml` (profiles: `free` minimal, `graph` Neo4j/Postgres+AGE, `observability` Langfuse/OTel)
- [ ] `infra/terraform/` (GCP Cloud Run, Pub/Sub, API Gateway, Artifact Registry, Secret Manager, optional Cloud SQL)
- [ ] `src/edif/` → `src/products/signal_radar/` safe refactor PR (keeping existing `/v1/*` routes untouched)
- [ ] `src/adapters/` concrete `$0` baseline implementations (`sqlite`, `duckdb`, `sqlite-graph`, `local-sha256`, `inprocess`, `state-machine`, `http-hmac-retry`, `stix-json`)
- [ ] Official regulator registry adapters (`SEBI` / `RBI` / `FCA` / `SEC` public registers — no scraping, freshness TTL, fail-closed `unverified_claim` fallback)
- [ ] Data privacy & compliance (DPDP/GDPR artifact TTL, right-to-erasure endpoint, PII scrubbing, submission consent)
- [ ] SLOs, alerting & backup-restore drills (99.5% uptime target, p95 text quick-check < 1.5s, detector degradation alerts)
- [ ] Continuous eval & override-to-benchmark feedback loop (measure false-positive/false-negative drift before promoting rule/model updates)
- [ ] Release automation (semver tags, changelog, signed container images, staging -> prod promotion)

---

## 5. Non-Negotiable Architecture Guardrails
1. **Default `$0.00` spend** — no silent free-to-paid fallback under any mode.
2. **Null-preserving schemas** — missing/uncomputed values serialize as `null`, never fabricated defaults.
3. **Evidence traceability** — every claim/signal links to SHA-256 artifact hashes, anchors, and model versions.
4. **Honest abstention & HITL** — conflicted, partial, or low-confidence cases fail closed to human review; overrides are append-only.
5. **Security by default** — SSRF/DNS-rebinding guards, magic-byte sniffing, presigned uploads, HMAC-SHA256 webhooks, prompt-injection isolation, zero secrets in git (`scripts/check_secrets.py`).
6. **Meta API compliance** — official APIs + user-submitted artifacts only; no scraping; `coverage_scope` tagged per artifact.
