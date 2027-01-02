"""Contract tests for EasingAI TrustLens TL-001 schemas and OpenAPI spec."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import HttpUrl, ValidationError

from trustlens.models import (
    Artifact,
    ArtifactIngestRequest,
    ArtifactModality,
    BoundingBox,
    CorrelationLink,
    CorrelationRelation,
    DetectorSignal,
    DetectorStatus,
    EntityIOC,
    EntityType,
    EvidenceAnchor,
    EvidenceItem,
    ReviewAction,
    ReviewDecision,
    ReviewState,
    RiskAssessment,
    TextSpan,
    ThreatCase,
    TimestampRange,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
OPENAPI_PATH = REPO_ROOT / "docs" / "openapi" / "trustlens-openapi.json"
VALID_SHA256 = "a" * 64


def test_unknown_fields_preserve_none() -> None:
    artifact = Artifact(
        artifact_id="art-1",
        case_id="case-1",
        modality=ArtifactModality.IMAGE,
        sha256=VALID_SHA256,
    )
    assert artifact.filename is None
    assert artifact.mime_type is None
    assert artifact.byte_size is None
    assert artifact.source_url is None
    assert artifact.content_text is None
    assert artifact.parent_artifact_id is None
    assert artifact.storage_ref is None

    evidence = EvidenceItem(
        evidence_id="ev-1",
        case_id="case-1",
        artifact_id="art-1",
        artifact_sha256=VALID_SHA256,
        modality=ArtifactModality.IMAGE,
        detector_id="image-forensics-cpu",
        summary="EXIF header absent.",
    )
    assert evidence.model_name is None
    assert evidence.model_version is None
    assert evidence.excerpt is None
    assert evidence.anchor is None
    assert evidence.confidence is None

    signal = DetectorSignal(
        signal_id="sig-1",
        case_id="case-1",
        artifact_id="art-1",
        detector_id="image-forensics-cpu",
        detector_status=DetectorStatus.UNAVAILABLE,
    )
    assert signal.category is None
    assert signal.severity is None
    assert signal.score is None
    assert signal.confidence is None
    assert signal.calibrated is False
    assert signal.rationale is None
    assert signal.error_code is None

    assessment = RiskAssessment(
        assessment_id="ra-1",
        case_id="case-1",
        abstained=True,
        review_required=True,
        uncertainty_reasons=["optional_detector_unavailable"],
        unavailable_modalities=[ArtifactModality.IMAGE],
        scorer_version="0.1.0",
    )
    assert assessment.risk_score is None
    assert assessment.risk_level is None
    assert assessment.primary_category is None
    assert assessment.confidence is None
    assert assessment.abstained is True
    assert assessment.review_required is True


def test_sha256_validation_rejects_invalid_digests() -> None:
    with pytest.raises(ValidationError):
        Artifact(
            artifact_id="art-bad",
            case_id="case-1",
            modality=ArtifactModality.TEXT,
            sha256="not-a-sha256",
        )
    with pytest.raises(ValidationError):
        Artifact(
            artifact_id="art-upper",
            case_id="case-1",
            modality=ArtifactModality.TEXT,
            sha256="A" * 64,
        )


def test_anchor_bounds_validation() -> None:
    with pytest.raises(ValidationError):
        TextSpan(start_char=10, end_char=5)
    with pytest.raises(ValidationError):
        TimestampRange(start_ms=5000, end_ms=1000)

    anchor = EvidenceAnchor(
        span=TextSpan(start_char=0, end_char=12),
        bbox=BoundingBox(x=0.1, y=0.2, width=0.3, height=0.4, normalized=True),
        timestamp=TimestampRange(start_ms=100, end_ms=1500),
    )
    assert anchor.span is not None and anchor.span.end_char == 12
    assert anchor.bbox is not None and anchor.bbox.normalized is True
    assert anchor.timestamp is not None and anchor.timestamp.end_ms == 1500


def test_immutable_records_are_frozen() -> None:
    evidence = EvidenceItem(
        evidence_id="ev-1",
        case_id="case-1",
        artifact_id="art-1",
        artifact_sha256=VALID_SHA256,
        modality=ArtifactModality.TEXT,
        detector_id="text-url-cpu",
        summary="Matched suspicious TLD.",
    )
    with pytest.raises(ValidationError):
        evidence.summary = "tampered"  # type: ignore[misc]

    decision = ReviewDecision(
        decision_id="rev-1",
        case_id="case-1",
        reviewer_id="analyst-1",
        action=ReviewAction.OVERRIDE,
        previous_review_state=ReviewState.PENDING_REVIEW,
        new_review_state=ReviewState.DISMISSED,
        rationale="Authorized internal phishing drill.",
    )
    with pytest.raises(ValidationError):
        decision.rationale = "tampered"  # type: ignore[misc]


def test_artifact_ingest_request_requires_payload_for_text_and_url() -> None:
    with pytest.raises(ValidationError):
        ArtifactIngestRequest(modality=ArtifactModality.TEXT)
    with pytest.raises(ValidationError):
        ArtifactIngestRequest(modality=ArtifactModality.URL)

    req = ArtifactIngestRequest(
        modality=ArtifactModality.URL,
        source_url=HttpUrl("https://example.com/login"),
    )
    assert req.content_text is None


def test_entity_correlation_and_case_serialization() -> None:
    entity = EntityIOC(
        entity_id="ent-1",
        case_id="case-1",
        entity_type=EntityType.DOMAIN,
        raw_value="example.com",
        artifact_ids=["art-1", "art-2"],
    )
    link = CorrelationLink(
        link_id="lnk-1",
        case_id="case-1",
        relation=CorrelationRelation.SHARED_IOC,
        source_id="art-1",
        target_id="art-2",
        source_modality=ArtifactModality.TEXT,
        target_modality=ArtifactModality.IMAGE,
        explanation="OCR domain matches email body URL.",
        entity_ids=[entity.entity_id],
    )
    case = ThreatCase(
        case_id="case-1", title="Synthetic multi-modal test", entities=[entity], correlations=[link]
    )
    dumped = case.model_dump(mode="json")
    assert dumped["latest_assessment"] is None
    assert dumped["latest_review_decision"] is None
    assert dumped["description"] is None


def test_openapi_contract_matches_exporter_and_covers_core_endpoints() -> None:
    assert OPENAPI_PATH.is_file(), "Run scripts/export_trustlens_openapi.py first"
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    try:
        import export_trustlens_openapi  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)

    expected = export_trustlens_openapi.render_openapi_json()
    actual = OPENAPI_PATH.read_text(encoding="utf-8")
    assert actual == expected

    spec = json.loads(actual)
    assert spec["openapi"].startswith("3.1")
    paths = set(spec["paths"])
    required = {
        "/v1/trustlens/health",
        "/v1/trustlens/detectors",
        "/v1/trustlens/adapters",
        "/v1/trustlens/providers/pricing-policy",
        "/v1/trustlens/cases",
        "/v1/trustlens/cases/{case_id}",
        "/v1/trustlens/cases/{case_id}/artifacts",
        "/v1/trustlens/cases/{case_id}/artifacts/upload-url",
        "/v1/trustlens/cases/{case_id}/analyze",
        "/v1/trustlens/cases/{case_id}/status",
        "/v1/trustlens/cases/{case_id}/stream",
        "/v1/trustlens/cases/{case_id}/evidence",
        "/v1/trustlens/cases/{case_id}/graph",
        "/v1/trustlens/cases/{case_id}/report",
        "/v1/trustlens/cases/{case_id}/export/stix",
        "/v1/trustlens/cases/{case_id}/reviews",
        "/v1/trustlens/mcp/tools",
        "/v1/trustlens/webhooks/subscriptions",
        "/v1/trustlens/webhooks/inbound/{source}",
    }
    assert required.issubset(paths)


def test_openapi_includes_meta_provenance_and_unverified_claim_fields() -> None:
    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]

    artifact_props = schemas["Artifact"]["properties"]
    ingest_props = schemas["ArtifactIngestRequest"]["properties"]
    for field in ("source_platform", "external_id", "coverage_scope"):
        assert field in artifact_props
        assert field in ingest_props

    assert "unverified_claim" in schemas["ClaimVerificationStatus"]["enum"]
    assert "claim_status" in schemas["EvidenceItem"]["properties"]
