# ADR-0007: TrustLens Multimodal Correlation and Abstention Policy

- **Status:** Accepted
- **Context:** Threat campaigns often span modalities (e.g., a phishing URL inside an image screenshot or an audio message referencing a spoofed domain). At the same time, individual detectors can disagree, fail, or lack coverage for a modality.
- **Options considered:**
  1. Always emit a binary `malicious` / `benign` label with a coerced numeric probability.
  2. Opaque black-box fusion model trained on unavailable labeled multimodal data.
  3. Explicit cross-modal entity/IOC correlation graph paired with an explainable weighted risk scorer and conservative abstention policy.
- **Decision:** Adopt option 3.
  - Normalize extracted indicators (`EntityIOC`) across modalities and record explicit `CorrelationLink` edges referencing supporting `evidence_ids`.
  - Compute `RiskAssessment` with per-signal `score_contributions`, explicit `uncertainty_reasons`, `abstained: bool`, and `review_required: bool`.
  - **Abstain and route to human review** when detector signals materially conflict, required modalities are unavailable/failed, evidence coverage is insufficient, or confidence falls below policy thresholds. When abstaining or lacking signal coverage, `risk_score` and `risk_level` may remain `null` rather than guessing `benign`.
- **Trade-offs:** Higher review volume during early CPU-baseline operation; eliminates dangerous false-negative "safe" verdicts and keeps every risk score human-auditable.
