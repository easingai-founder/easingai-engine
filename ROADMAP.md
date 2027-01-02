# EasingAI Engineering Roadmap

## Mission
Build **EDIF** (EasingAI Data Intelligence Framework), a provider-agnostic data intelligence and API orchestration layer inside `easingai-engine`. **Signal Radar** is its first product use case: discover, enrich, verify, score, digest, and route startup programmes, grants, credits, hackathons, and developer opportunities for EasingAI.

## Product boundaries
- **EasingAI Platform (`easingai-founder/easingai`):** product applications, dashboards, enterprise workflows, and user experience.
- **EDIF (`easingai-engine/src/edif/`):** provider registry, resilience/circuit breakers, normalized contracts, provenance, spend controls, and orchestration APIs.
- **Signal Radar (`easingai-engine`):** opportunity discovery, claim verification, trust-tier classification, eligibility/fit scoring, human-review routing, ranking, and digests.
- **Opportunity Command Center:** existing Lovable user-facing application; integrate via authenticated `/v1/command-center/*` APIs without replacing its UI or losing `localStorage` data.
- **APIForge Studio:** separate future developer-facing API product; not an MVP dependency.

## Milestones (M0–M10)

| Milestone | Scope | Status | Reference |
| :--- | :--- | :--- | :--- |
| **M0 — Foundation & specification** | Product brief, architecture, ADRs (`0001`–`0004`), repo standards, security baseline | **Complete** | [Issue #1](https://github.com/easingai-founder/easingai-engine/issues/1), [PRODUCT_BRIEF.md](docs/PRODUCT_BRIEF.md) |
| **M1 — Provider evaluation** | AIsa account/credit verification, TinyFish free-tier limits, MCP inspection | **Partially complete** (TinyFish docs audited; AIsa & live TinyFish key pending) | [Issue #2](https://github.com/easingai-founder/easingai-engine/issues/2), [VENDOR_SCORECARD.md](docs/VENDOR_SCORECARD.md) |
| **M2 — Provider abstraction** | Typed provider protocol, registry, normalized envelope, atomic `$0` SQLite spend guard, optional TinyFish adapter | **Complete** | [Issue #3](https://github.com/easingai-founder/easingai-engine/issues/3) |
| **M3 — Signal Radar MVP** | Deterministic normalization, deduplication, conflict detection, stale/future-dated guards | **Complete** | [Issue #4](https://github.com/easingai-founder/easingai-engine/issues/4) |
| **M4 — Trust, verification & ranking** | Claim-level verification, UTC lifecycle expiry, `SourceTrustTier` + `SourceAuthorityTier`, fail-closed human-review routing, explainable `factor_scores`, provenance timestamps | **Complete** | [Issue #5](https://github.com/easingai-founder/easingai-engine/issues/5) |
| **M5 — Product integration** | Backend dual-read SQLite store, manual override preservation, review audit trail, timezone-aware APIs, migration/rollback guide | **Backend complete** (Lovable frontend schema/mapper pending) | [Issue #6](https://github.com/easingai-founder/easingai-engine/issues/6), [COMMAND_CENTER_INTEGRATION.md](docs/COMMAND_CENTER_INTEGRATION.md) |
| **M6 — Operational readiness** | CI (Ruff, mypy, secret scan, markdown links, OpenAPI drift, roadmap contracts, PR overlap), JSON logs with redaction, `GET /v1/metrics`, non-root Dockerfile, SQLite backup/restore runbook | **Complete** (`#8`, `#29`) | [Issue #7](https://github.com/easingai-founder/easingai-engine/issues/7), [OPERATIONS.md](docs/OPERATIONS.md) |
| **M7 — Resilience & policy governance** | Per-provider `CircuitBreakerRegistry`, operator-managed trusted-domain allowlists (`EDIF_TRUSTED_SOURCE_DOMAINS`, etc.), read-only `GET /v1/policy`, HTTP 503 fail-fast | **Complete** | `src/edif/resilience.py`, `src/edif/config.py` |
| **M8 — Intelligence & personalization** | `OrganizationProfile` eligibility/fit scoring (`POST /v1/opportunities/score-fit`), JSON & Markdown Signal Radar digests (`GET /v1/command-center/digest`) | **Core complete** (n8n/webhook delivery next) | `src/edif/relevance.py`, `src/edif/digest.py` |
| **M9 — Multi-tenant scale & auth** | PostgreSQL/Redis migration from single-host SQLite, per-user RBAC / OIDC / Auth0, key rotation, rate limiting, DNS-rebinding SSRF pinning (DNS preflight landed in `#30`) | **In progress** | Prerequisite before public multi-user launch |
| **M10 — Agent orchestration & platform SDK** | 23 hexagonal ports & `free|hybrid|priced` cost-tier switching (ADR-0010, `#28`), multi-provider LLM routing with strict cost caps, RAG/GraphRAG pipelines, OpenAPI SDK generation for `easingai` platform | **In progress** | Connects `easingai` UI to `easingai-engine` |
| **M11 — Production & Commercial GA** | Multi-tenant isolation, DPDP/GDPR data retention & deletion APIs, availability/latency SLOs & alerting, override-to-eval regression loop, official regulator registry adapters (SEBI/RBI/FCA/SEC), signed container releases & IaC | **Planned** | Full-fledged product readiness |

## Non-negotiable engineering guardrails
- Default spend is **$0**. No billable provider requests, subscriptions, or top-ups without explicit user approval for a defined cap.
- Never store credentials in source control, issue bodies, logs, or frontend bundles.
- All external claims carry source URL, retrieval time, verification time, and confidence/evidence status.
- Unknown information stays unknown. Never invent dates, eligibility, benefits, or provider capabilities.
- Preserve existing Lovable projects and user data. Use migration/rollback plans before changing persistence.
- Prefer simple architecture and existing infrastructure; add databases, queues, and paid services only when justified.
- Work on feature branches; use pull requests and CI. Do not push directly to `main` for feature work.

## Definition of ready & done
- **Ready:** clear problem, scope, dependencies, acceptance criteria, security/cost constraints, and test strategy.
- **Done:** implementation reviewed, lint/type/secret/test checks pass in CI, docs updated, evidence linked, secrets absent, and cost/operational implications recorded.

## Issue index
- [#1 Product scope and architecture](https://github.com/easingai-founder/easingai-engine/issues/1)
- [#2 AIsa and provider audit](https://github.com/easingai-founder/easingai-engine/issues/2)
- [#3 Provider registry and cost-aware adapters](https://github.com/easingai-founder/easingai-engine/issues/3)
- [#4 Signal Radar discovery MVP](https://github.com/easingai-founder/easingai-engine/issues/4)
- [#5 Verification and ranking](https://github.com/easingai-founder/easingai-engine/issues/5)
- [#6 Opportunity Command Center integration](https://github.com/easingai-founder/easingai-engine/issues/6)
- [#7 CI, security and operations](https://github.com/easingai-founder/easingai-engine/issues/7)
- [Vendor & zero-cost tool scorecard](docs/VENDOR_SCORECARD.md)
- [Daily build log](docs/DAILY_BUILD_LOG.md)

## Product Track: EasingAI TrustLens
- [TrustLens Backend Roadmap (`docs/TRUSTLENS_ROADMAP.md`)](docs/TRUSTLENS_ROADMAP.md) — multimodal threat intelligence engine (`TL-M0`–`TL-M3`, `TL-M5`), issues [TL-001 (#10)](https://github.com/easingai-founder/easingai-engine/issues/10)–[TL-011 (#20)](https://github.com/easingai-founder/easingai-engine/issues/20) and Meta API / financial scam pack [TL-017 (#23)](https://github.com/easingai-founder/easingai-engine/issues/23)–[TL-019 (#25)](https://github.com/easingai-founder/easingai-engine/issues/25).
- Companion dashboard issues (`TL-012`–`TL-016`, `TL-020`) are tracked in `easingai-founder/easingai` (`TL-M4`, `TL-M5`).
