# EasingAI TrustLens — Backend Roadmap (`easingai-engine`)

## Mission
Implement the modular FastAPI threat intelligence backend for **EasingAI TrustLens** inside `easingai-engine` (`src/trustlens/`), reusing EDIF's battle-tested patterns for provenance, `$0` spend control, fail-closed human review routing, circuit breakers, structured observability, and CI.

The React investigation dashboard lives in [`easingai-founder/easingai`](https://github.com/easingai-founder/easingai/blob/main/docs/TRUSTLENS_ROADMAP.md).

## Planned Module Layout
```text
src/
├── edif/                      # Existing EDIF & Signal Radar backend (unchanged)
└── trustlens/                 # New modular TrustLens package (TL-001..TL-011)
    ├── models.py              # ThreatCase, Artifact, EvidenceItem, EntityIOC, DetectorSignal, CorrelationLink, RiskAssessment, ReviewDecision
    ├── store.py               # SQLiteTrustLensStore + SHA-256 artifact store + immutable audit log
    ├── registry.py            # ModalityDetector protocol, DetectorRegistry, feature flags
    ├── url_guard.py           # SSRF + DNS-rebinding + redirect-hop hardened URL validator
    ├── sources/
    │   ├── meta_ad_library.py # Official Meta Ad Library API adapter (EU/UK commercial + global political/issue) (TL-017)
    │   └── instagram_graph.py # Official IG Graph API: Business Discovery & 30/7d Hashtag Search (TL-018)
    ├── detectors/
    │   ├── text_url.py        # Phishing URL heuristics, message deception, entity/IOC extraction (TL-004)
    │   ├── financial_scam.py  # Investment/crypto/loan scam red flags & Before You Invest checklist (TL-019)
    │   ├── image.py           # EXIF/ELA/noise forensics + optional OCR & synthetic classifier (TL-005)
    │   ├── audio.py           # Codec/spectral deepfake indicators + optional STT/anti-spoofing (TL-006)
    │   └── video.py           # Container metadata, keyframe sampling, A/V track dispatch (TL-007)
    ├── correlation.py         # Cross-modal entity/IOC graph & compound threat rules (TL-008)
    ├── scoring.py             # Explainable weighted risk scorer, uncertainty & abstention (TL-008)
    ├── orchestrator.py        # Bounded state-machine investigation runner & trace log (TL-009)
    ├── report.py              # Evidence-cited JSON/Markdown threat intelligence reports (TL-009)
    ├── review.py              # Fail-closed HITL review routing & override policy (TL-010)
    └── api.py                 # FastAPI router mounted under /v1/trustlens/*
```

## Meta API Strategy & Verified Constraints (Dec 2026)
- **No scraping:** Official APIs + user-submitted artifacts only.
- **Meta Ad Library API (`ads_archive`, [TL-017](https://github.com/easingai-founder/easingai-engine/issues/23)):** Non-political commercial ads are covered **only for UK/EU delivery (past 1 year)**; outside UK/EU (including **India**), only social-issue/election/political ads (past 7 years) are returned. Keep tokenized `ad_snapshot_url` strictly server-side and tag `coverage_scope` on every ingested artifact.
- **Instagram Graph API ([TL-018](https://github.com/easingai-founder/easingai-engine/issues/24)):** Basic Display API retired Dec 2024. Supports Business Discovery (**exact username only**, Business/Creator accounts) and Hashtag Search (**30 unique hashtags / 7-day rolling quota**). Requires Meta App Review; degrade cleanly when unconfigured.
- **Meta Content Library API:** Restricted to approved academic/non-profit researchers — **not eligible** for commercial/pre-incorporation startup use.
- **Global consumer path ([TL-019](https://github.com/easingai-founder/easingai-engine/issues/25)):** User-submitted links, screenshots, captions, voice notes, and screen-recorded reels work **globally (including India)** with zero App Review and feed directly into the Investment & Financial Scam Detection Pack.

## Reused EDIF Primitives
- **Auth & runtime:** `EDIF_API_KEY` bearer guard (fails closed in prod), request IDs, health checks (`src/edif/api.py`).
- **Observability:** `JsonLogFormatter`, `MetricsRegistry`, `log_event` (`src/edif/observability.py`).
- **Resilience & spend:** `CircuitBreakerRegistry` (`src/edif/resilience.py`) and deny-by-default `SQLiteSpendLedger` (`src/edif/sqlite_budget.py`).
- **Evidence & review philosophy:** Conservative fail-closed verification (`src/edif/evidence_verification.py`), trust/review policy (`src/edif/trust_policy.py`), and append-only audit pattern (`src/edif/opportunity_store.py`).

## Optional Dependency Strategy (CPU Baseline First)
- **Core (`pyproject.toml` default):** Pure Python + existing deps (`fastapi`, `uvicorn`, `pydantic`, `httpx`) power URL/text phishing analysis, financial scam red flags, entity/IOC extraction, metadata inspection, optional Meta/IG REST adapters, correlation, explainable scoring, report generation, and HITL review with `$0` spend and fast CI.
- **Optional extras (`[project.optional-dependencies]`):**
  - `trustlens-vision`: Pillow / NumPy / OpenCV / OCR / optional synthetic-image model adapter (`TL-005`).
  - `trustlens-audio`: audio decoding / spectral features / optional `faster-whisper` & anti-spoofing adapter (`TL-006`).
  - `trustlens-video`: `ffmpeg` / OpenCV frame sampling (`TL-007`).
  - `trustlens-ml`: optional Hugging Face / PyTorch transformer adapters for text/image/audio (`TL-004`–`TL-006`).
- Missing optional extras degrade cleanly to `unavailable` or `partial` status reported by `GET /v1/trustlens/detectors` — never crashing FastAPI startup.

## Milestones & Issues (`easingai-engine`)

| Milestone | Scope | Issues |
| :--- | :--- | :--- |
| **TL-M0: Architecture & Baseline** | ADRs, schemas, threat taxonomy, `/v1/trustlens/*` OpenAPI contract, eval plan | [TL-001 (#10)](https://github.com/easingai-founder/easingai-engine/issues/10) |
| **TL-M1: Core Ingestion & Evidence Ledger** | SQLite store, SHA-256 hashing, upload guards, detector registry, SSRF hardening | [TL-002 (#11)](https://github.com/easingai-founder/easingai-engine/issues/11), [TL-003 (#12)](https://github.com/easingai-founder/easingai-engine/issues/12) |
| **TL-M2: Multimodal Detectors** | Text/URL & IOCs, financial scam pack, image forensics & OCR, audio deepfake indicators & STT, video keyframe/A-V, official Meta Ad Library & IG Graph adapters | [TL-004 (#13)](https://github.com/easingai-founder/easingai-engine/issues/13), [TL-005 (#14)](https://github.com/easingai-founder/easingai-engine/issues/14), [TL-006 (#15)](https://github.com/easingai-founder/easingai-engine/issues/15), [TL-007 (#16)](https://github.com/easingai-founder/easingai-engine/issues/16), [TL-017 (#23)](https://github.com/easingai-founder/easingai-engine/issues/23), [TL-018 (#24)](https://github.com/easingai-founder/easingai-engine/issues/24), [TL-019 (#25)](https://github.com/easingai-founder/easingai-engine/issues/25) |
| **TL-M3: Correlation, Explainability & HITL** | Cross-modal correlation, explainable scoring & abstention, bounded orchestrator & reports, review API & audit trail | [TL-008 (#17)](https://github.com/easingai-founder/easingai-engine/issues/17), [TL-009 (#18)](https://github.com/easingai-founder/easingai-engine/issues/18), [TL-010 (#19)](https://github.com/easingai-founder/easingai-engine/issues/19) |
| **TL-M5: Evaluation & Demo Readiness** | Reproducible benchmarks, adversarial security tests, model cards & Responsible AI docs | [TL-011 (#20)](https://github.com/easingai-founder/easingai-engine/issues/20) |
| **TL-M6: Productization & GA Readiness** | Multi-tenant RBAC/Auth, DPDP/GDPR artifact TTL & deletion, SLOs & alerting, override-to-eval regression loop, official SEBI/RBI/FCA/SEC registry adapters, release automation & IaC | Planned (post-`TL-M5` backlog) |

### Active Progress Snapshot (2027-01-02)
- **Merged:** `TL-001` architecture & OpenAPI (`#22`), Meta strategy (`#26`), ADR-0010 / 23 ports / cost tiers (`#28`), CI hygiene & roadmap contract gate (`#29`), `/v1/fetch` fail-closed DNS preflight (`#30`), `TL-019` offline financial scam pack + unverified regulatory claims (`#31`).
- **In review:** `#32` (`TL-003` modular detector registry + `source_platform`/`external_id`/`coverage_scope`/`unverified_claim` contract alignment).
- **Next P0 queue:** `TL-002` (SQLite evidence store & SHA-256 ledger) -> `TL-003` redirect-pinning URL guard -> `TL-004` (phishing URL/text & IOC detector) -> `TL-008` + `TL-010` minimal vertical slice alongside `easingai` `TL-012`.

## Companion Frontend Issues (`easingai-founder/easingai`)
- [TL-012 (#2)](https://github.com/easingai-founder/easingai/issues/2) — React/Vite/TS/Tailwind scaffold & typed client (`TL-M4`)
- [TL-013 (#3)](https://github.com/easingai-founder/easingai/issues/3) — Case submission, multimodal upload & triage queue (`TL-M4`)
- [TL-014 (#4)](https://github.com/easingai-founder/easingai/issues/4) — Evidence traceability, correlation graph & report UI (`TL-M4`)
- [TL-015 (#5)](https://github.com/easingai-founder/easingai/issues/5) — Human-in-the-loop review console & audit timeline (`TL-M4`)
- [TL-020 (#8)](https://github.com/easingai-founder/easingai/issues/8) — Pre-Investment Quick-Check & Meta/Instagram Source Monitor UI (`TL-M4`)
- [TL-016 (#6)](https://github.com/easingai-founder/easingai/issues/6) — Docker Compose demo, synthetic sample pack & walkthrough (`TL-M5`)

## Definition of Ready & Done
Follows [ROADMAP.md](../ROADMAP.md):
- **Ready:** clear scope, dependencies, acceptance criteria, security/cost constraints, test plan.
- **Done:** reviewed PR, `ruff check`, `ruff format --check`, `mypy src`, secret scan, and `pytest` passing in CI; docs updated; unknown limitations honestly recorded.
