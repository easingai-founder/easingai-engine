# ADR-0006: TrustLens Immutable Evidence Metadata and SHA-256 Hashing

- **Status:** Accepted
- **Context:** Digital threat investigations require auditable, tamper-evident links between raw submitted artifacts, extracted evidence, detector signals, correlation links, and reports. Fabricating default values or overwriting evidence destroys evidentiary value.
- **Options considered:**
  1. Mutable database rows with optional checksums and default placeholder strings/scores.
  2. Content-addressed SHA-256 artifact hashing with frozen, null-preserving Pydantic provenance records.
- **Decision:** Adopt option 2.
  - Every ingested artifact (`text`, `url`, `image`, `audio`, `video`) is hashed with SHA-256 at intake and stored immutably alongside `byte_size` and observed `mime_type` (or `null` when unavailable).
  - Every `EvidenceItem` is frozen and carries `artifact_id`, `artifact_sha256`, optional modality-appropriate anchors (`span_start`/`span_end` for text, `bbox` for image/video frames, `timestamp_start_ms`/`timestamp_end_ms` for audio/video), `detector_id`, `model_name`, and `model_version`.
  - Unknown or missing metadata fields remain `null`; defaults such as `0.5` confidence or `"unknown"` model names are prohibited.
- **Trade-offs:** Slightly larger metadata payloads and stricter validation; guarantees reproducible forensics, clear provenance in UI citations, and zero silent fabrication.
