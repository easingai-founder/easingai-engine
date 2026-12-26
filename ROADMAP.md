# EasingAI Engineering Roadmap

## Mission
Build EDIF (EasingAI Data Intelligence Framework), a provider-agnostic data intelligence and API orchestration layer. Signal Radar is its first product use case: discover, enrich, verify and rank startup programmes, grants, credits, hackathons and developer opportunities for EasingAI.

## Product boundaries
- **EDIF:** provider registry, routing, normalized contracts, provenance, cost controls and orchestration APIs.
- **Signal Radar:** opportunity discovery, evidence verification, eligibility analysis, scoring and delivery.
- **Opportunity Command Center:** existing user-facing application; integrate rather than replace it.
- **APIForge Studio:** separate future developer-facing API product; not an MVP dependency.

## Milestones
1. **M0 — Foundation & specification:** product scope, architecture, ADRs, repo standards and security baseline. Issue #1.
2. **M1 — Provider evaluation:** AIsa account/credit verification, MCP inspection and provider comparison using free discovery only. Issue #2.
3. **M2 — Provider abstraction:** typed provider contracts, registry, routing, normalized evidence envelope and hard cost guardrails. Issue #3.
4. **M3 — Signal Radar MVP:** discover opportunities and normalize source-backed records. Issue #4.
5. **M4 — Trust & relevance:** verification, conflict detection, freshness and explainable scoring. Issue #5.
6. **M5 — Product integration:** connect the existing Opportunity Command Center without data loss. Issue #6.
7. **M6 — Operational readiness:** CI, tests, security, observability, deployment and backup runbooks. Issue #7.

## Non-negotiable engineering guardrails
- Default spend is **$0**. No billable provider requests, subscriptions or top-ups without explicit user approval for a defined cap.
- Never store credentials in source control, issue bodies, logs or frontend bundles.
- All external claims must carry source URL, retrieval time, verification time and confidence/evidence status.
- Unknown information stays unknown. Never invent dates, eligibility, benefits or provider capabilities.
- Preserve existing Lovable projects and user data. Use migration/rollback plans before changing persistence.
- Prefer simple architecture and existing infrastructure; add databases, queues and paid services only when justified.
- Work on feature branches; use pull requests and CI. Do not push directly to main for feature work.

## Definition of ready
An issue has a clear problem, scope, dependencies, acceptance criteria, security/cost constraints and test strategy.

## Definition of done
Implementation is reviewed, tests pass, docs are updated, evidence is linked, secrets are absent, and cost/operational implications are recorded.

## Issue index
- [#1 Product scope and architecture](https://github.com/easingai-founder/easingai-engine/issues/1)
- [#2 AIsa and provider audit](https://github.com/easingai-founder/easingai-engine/issues/2)
- [#3 Provider registry and cost-aware adapters](https://github.com/easingai-founder/easingai-engine/issues/3)
- [#4 Signal Radar discovery MVP](https://github.com/easingai-founder/easingai-engine/issues/4)
- [#5 Verification and ranking](https://github.com/easingai-founder/easingai-engine/issues/5)
- [#6 Opportunity Command Center integration](https://github.com/easingai-founder/easingai-engine/issues/6)
- [#7 CI, security and operations](https://github.com/easingai-founder/easingai-engine/issues/7)
- [Vendor & zero-cost tool scorecard](docs/VENDOR_SCORECARD.md)

## Current build status

- **Foundation scaffold:** FastAPI app, provider protocol/registry, provider metadata, normalized opportunity/evidence contracts and spend guard committed on the feature branch.
- **Signal Radar core:** deterministic deduplication, freshness marking and conflicting-field detection implemented. Optional TinyFish Search and Fetch adapters are implemented; they remain disabled until a server-side API key is configured and explicitly enabled.
- **Operations:** liveness/readiness, provider inventory, usage/request counters and bearer-token API authentication added. Production requests fail closed if the API key is missing. CI runs Ruff, mypy and pytest.
- **Safety:** no paid provider requests, credentials or database configured. Demo provider performs no network calls and intentionally returns no fabricated records.
- **Latest verified CI:** successful GitHub Actions run for commit `bed1609db017fcac5ed3df9ad30315d8a947b7fa` (Ruff, mypy, pytest).
- **Known blockers before deployment:** API bearer-token auth is a basic service key, not full user/role authorization; usage ledger is in-memory; TinyFish backend key and live quota are unverified. Keep the API private until identity, durable limits and deployment controls are completed.

## Daily execution log

- **2026-12-11:** Implemented EDIF API scaffold, provider abstraction, deny-by-default spend guard, optional TinyFish Search/Fetch adapters, source retrieval endpoint, Signal Radar normalization/deduplication/conflict detection, bearer-token auth, request counters, docs and GitHub Actions CI. Latest CI passed (Ruff, mypy, pytest). No external provider calls; spend $0. Next: evidence-to-opportunity verification and production-grade auth/usage controls.
