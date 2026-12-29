# ADR-0008: TrustLens Human-in-the-Loop Override Semantics

- **Status:** Accepted
- **Context:** Automated threat detectors make mistakes on novel attacks, satire, legitimate urgent communications, and degraded media. Analysts must be able to override verdicts without destroying the audit trail of what automated detectors originally produced.
- **Options considered:**
  1. Update automated `RiskAssessment` rows in place when a reviewer submits a decision.
  2. Append-only `ReviewDecision` audit log layered over immutable automated assessments (mirroring EDIF's `opportunity_store.py` dual-read/override pattern).
- **Decision:** Adopt option 2.
  - Automated `DetectorSignal`, `CorrelationLink`, and `RiskAssessment` records are never edited or deleted by human review actions.
  - Every analyst action (`approve`, `escalate`, `dismiss`, `override`, `request_more_info`) appends a frozen `ReviewDecision` record containing `reviewer_id`, `previous_review_state`, `new_review_state`, optional `override_risk_level`, `rationale`, `referenced_evidence_ids`, and UTC timestamp.
  - API responses expose both the immutable automated `RiskAssessment` and the latest effective human `ReviewDecision` alongside the full chronological history.
  - High-impact or abstained cases default to `review_required=True` (fail closed).
- **Trade-offs:** Clients must render automated vs. human-reviewed states side by side; ensures complete accountability, legal/forensic integrity, and unbiased benchmark evaluation of raw detector performance.
