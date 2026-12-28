# EasingAI TrustLens — Architecture Specification

- **Status:** Accepted (TL-001 baseline)
- **Tracked issue:** [TL-001 (#10)](https://github.com/easingai-founder/easingai-engine/issues/10)
- **Backend roadmap:** [TRUSTLENS_ROADMAP.md](TRUSTLENS_ROADMAP.md)
- **OpenAPI contract:** [`docs/openapi/trustlens-openapi.json`](openapi/trustlens-openapi.json)
- **Threat taxonomy & eval plan:** [TRUSTLENS_THREAT_TAXONOMY.md](TRUSTLENS_THREAT_TAXONOMY.md)

## 1. Repository Boundaries (No New Repo Required)

EasingAI TrustLens is built inside the **two existing repositories** without creating a third repository:

| Layer | Repository | Changes to Existing Functionality |
| :--- | :--- | :--- |
| **Investigation Dashboard & Demo** | `easingai-founder/easingai` | Additive React/Vite/TS/Tailwind app + typed OpenAPI client consuming `/v1/trustlens/*` (`TL-012`–`TL-016`). Existing docs/platform architecture remain intact. |
| **Backend Intelligence & Orchestration** | `easingai-founder/easingai-engine` | Additive `src/trustlens/` package mounted under `/v1/trustlens/*` (`TL-001`–`TL-011`). **Existing `src/edif/` routes, schemas, SQLite stores, and tests remain unchanged.** Only a minimal router mount (`app.include_router(...)`) will be added in `src/edif/api.py` when `TL-002` introduces the live router. |

Keeping TrustLens as a sibling package (`src/trustlens/`) inside `easingai-engine` lets it reuse battle-tested EDIF primitives (auth, observability, circuit breakers, `$0` spend ledger, fail-closed review policy) while preserving strict isolation from Signal Radar.

## 2. Module Layout

```text
src/
├── edif/                      # Existing EDIF & Signal Radar backend (unchanged)
│   ├── api.py                 # Shared FastAPI app, bearer auth, request IDs, health routes
│   ├── config.py              # Environment configuration
│   ├── observability.py       # JsonLogFormatter, MetricsRegistry, log_event
│   ├── resilience.py          # CircuitBreakerRegistry
│   ├── sqlite_budget.py       # SQLiteSpendLedger ($0 deny-by-default)
│   ├── trust_policy.py        # Conservative fail-closed review routing philosophy
│   └── evidence_verification.py
└── trustlens/                 # New modular TrustLens package (TL-001..TL-011)
    ├── __init__.py
    ├── models.py              # Frozen Pydantic v2 contracts (TL-001)
    ├── store.py               # SQLiteTrustLensStore + content-addressed artifact store + audit trail (TL-002)
    ├── registry.py            # ModalityDetector protocol, DetectorRegistry, feature flags (TL-003)
    ├── url_guard.py           # SSRF + DNS-rebinding + redirect-hop hardened URL validator (TL-003)
    ├── detectors/
    │   ├── text_url.py        # Phishing URL heuristics, deception cues, entity/IOC extraction (TL-004)
    │   ├── image.py           # EXIF/ELA/noise forensics + optional OCR & synthetic classifier (TL-005)
    │   ├── audio.py           # Codec/spectral deepfake indicators + optional STT/anti-spoofing (TL-006)
    │   └── video.py           # Container metadata, keyframe sampling, A/V track dispatch (TL-007)
    ├── correlation.py         # Cross-modal entity/IOC graph & compound threat rules (TL-008)
    ├── scoring.py             # Explainable weighted risk scorer, uncertainty & abstention (TL-008)
    ├── orchestrator.py        # Bounded state-machine investigation runner & trace log (TL-009)
    ├── report.py              # Evidence-cited JSON/Markdown threat intelligence reports (TL-009)
    ├── review.py              # Fail-closed HITL review routing & append-only overrides (TL-010)
    └── api.py                 # FastAPI router mounted under /v1/trustlens/* (TL-002..TL-010)
```

## 3. Reused EDIF Primitives

| Primitive | Source | TrustLens Usage |
| :--- | :--- | :--- |
| Bearer Auth & Fail-Closed Prod Guard | `src/edif/api.py` (`request_context`) | Protects all `/v1/trustlens/*` routes automatically when mounted on the EDIF FastAPI app. |
| Request IDs & Injection Guard | `src/edif/api.py` (`X-Request-ID`) | Correlates case intake, detector runs, reports, and review actions in structured logs. |
| Structured JSON Logs & Secret Redaction | `src/edif/observability.py` | Logs detector timings, abstentions, and errors without leaking credentials or raw payloads. |
| Runtime Metrics | `src/edif/observability.py` (`MetricsRegistry`) | Tracks `/v1/trustlens/*` request counts, latencies, and error rates. |
| Circuit Breakers | `src/edif/resilience.py` (`CircuitBreakerRegistry`) | Isolates failing or slow optional detectors/adapters without cascading outages. |
| `$0` Deny-by-Default Spend Ledger | `src/edif/sqlite_budget.py` (`SQLiteSpendLedger`) | Blocks accidental paid API/LLM invocations unless explicitly enabled and budgeted. |
| Evidence-First & Fail-Closed Policy | `src/edif/evidence_verification.py`, `src/edif/trust_policy.py` | Establishes the null-preserving, conflict-escalating, human-review-by-default contract. |

## 4. End-to-End Architecture

```mermaid
flowchart TB
  subgraph Client["easingai (React / Vite / TS / Tailwind — TL-012..TL-015)"]
    UI["Triage Queue & Submission UI"]
    GraphUI["Evidence Inspector & Correlation Graph"]
    ReviewUI["HITL Review Console & Audit History"]
  end

  subgraph Shared["easingai-engine Shared Shell (src/edif/ — Unchanged)"]
    Auth["Bearer Auth & Request-ID Middleware"]
    Obs["JSON Logs & MetricsRegistry"]
    CB["CircuitBreakerRegistry"]
    Spend["SQLiteSpendLedger ($0 Default)"]
  end

  subgraph Core["src/trustlens/ (New Modules — TL-001..TL-011)"]
    API["FastAPI Router (/v1/trustlens/*)"]
    Guard["SSRF / DNS-Rebinding URL Guard & Upload Caps"]
    Ledger["SQLiteTrustLensStore + SHA-256 Artifact Store"]
    Orch["Bounded State-Machine Orchestrator (TL-009)"]
    Reg["DetectorRegistry (Feature Flags & Optional Extras)"]

    subgraph Detectors["Modular Detectors (CPU Baseline + Optional ML)"]
      DText["Text / URL & IOC Extractor (TL-004)"]
      DImg["Image Forensics & OCR (TL-005)"]
      DAud["Audio Deepfake & STT (TL-006)"]
      DVid["Video Keyframe & A/V (TL-007)"]
    end

    Corr["Cross-Modal Correlation Graph (TL-008)"]
    Score["Explainable Risk Scorer & Abstention (TL-008)"]
    Report["Cited Report Generator JSON/MD (TL-009)"]
    HITL["HITL Review Router & Append-Only Audit (TL-010)"]
  end

  subgraph Human["Human Analysts (Always in Loop for Uncertain / High-Impact Cases)"]
    Analyst["Security Analyst / Reviewer"]
  end

  UI -->|Typed OpenAPI REST| Auth
  GraphUI -->|Typed OpenAPI REST| Auth
  ReviewUI -->|Typed OpenAPI REST| Auth
  Auth --> API
  API --> Obs
  API --> Guard
  Guard --> Ledger
  API --> Orch
  Orch --> CB
  Orch --> Spend
  Orch --> Reg
  Reg --> DText
  Reg --> DImg
  Reg --> DAud
  Reg --> DVid
  DText --> Ledger
  DImg --> Ledger
  DAud --> Ledger
  DVid --> Ledger
  Ledger --> Corr
  Corr --> Score
  Score --> Report
  Score --> HITL
  HITL --> Ledger
  Analyst --> ReviewUI
```

## 5. Data Integrity & Null-Preservation Contract

Every TrustLens schema in `src/trustlens/models.py` enforces three invariants:
1. **No fabricated defaults:** Missing or uncomputed fields (e.g., `confidence`, `risk_score`, `model_version`, `mime_type`, `span`, `bbox`, `timestamp_start_ms`, `verdict`) serialize as `null` rather than invented defaults such as `0.0`, `0.5`, or `"unknown"`.
2. **Immutable provenance:** `EvidenceItem`, `DetectorSignal`, `CorrelationLink`, `RiskAssessment`, and `ReviewDecision` are frozen Pydantic models (`frozen=True`). Every evidence item references an artifact ID and its lowercase 64-character hex SHA-256 digest plus producing detector/model name and version when applicable.
3. **Append-only human review:** Reviewer decisions (`ReviewDecision`) are appended to an immutable audit log and never mutate automated `DetectorSignal` or `RiskAssessment` records.

## 6. Autonomy Boundaries (Today vs. Future)

TrustLens uses a **bounded, human-supervised workflow**, not unconstrained autonomous agents:

| Stage | Current / Prototype (`TL-001`–`TL-016`) | Future Evolution | Human Role |
| :--- | :--- | :--- | :--- |
| **Intake & Hashing** | Deterministic API + SSRF guard + SHA-256 content-addressing | Scheduled feeds, webhook/email gateways, SIEM connectors | Submits cases or configures trusted ingestion channels |
| **Detection** | Deterministic CPU baseline + optional open-source ML adapters | GPU-accelerated forensic models, C2PA/Content Credentials checks, threat-intel feed adapters | Approves new adapters, thresholds, and spend ceilings |
| **Orchestration** | Bounded state-machine runner (`TL-009`) with hard step/time/budget limits | Adaptive playbook routing across specialized detectors based on case cues | Defines playbook policy and guardrails |
| **Correlation & Scoring** | Rule-based entity/IOC graph + explainable weighted scorer + abstention | Calibrated ensemble scoring, campaign clustering across cases, drift monitoring | Validates weight calibration and investigates novel campaigns |
| **Decisions & Overrides** | Fail-closed HITL review queue; append-only overrides | Feedback loop into benchmark regression suites (never silent auto-retraining) | **Owns final adjudication** on conflicted, abstained, or high-impact cases |

## 7. Security & Cost Guardrails
- **`$0` default spend:** Pure-Python CPU baseline runs offline/locally with zero paid API keys. Optional ML/vision/audio/video extras fail gracefully to `unavailable` status without crashing FastAPI startup.
- **Prompt-injection isolation:** Extracted text from suspicious URLs, OCR, and STT is always treated as untrusted data, never executed or spliced into system instructions.
- **No silent fallbacks:** Missing optional dependencies or timeouts yield explicit `partial`, `unavailable`, or `abstained` statuses — never fabricated clean verdicts.
- **Zero credentials in source control:** Enforced by `scripts/check_secrets.py`.

## 8. Related ADRs
- [ADR-0005: Modular Open-Source Detector Strategy](ADR/0005-trustlens-modular-detectors.md)
- [ADR-0006: Immutable Evidence Metadata and SHA-256 Hashing](ADR/0006-trustlens-immutable-evidence.md)
- [ADR-0007: Multimodal Correlation and Abstention Policy](ADR/0007-trustlens-correlation-and-abstention.md)
- [ADR-0008: Human-in-the-Loop Override Semantics](ADR/0008-trustlens-hitl-override-semantics.md)
