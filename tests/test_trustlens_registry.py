"""Unit tests for TL-003 modular detector registry and TL-019 adapter."""

from __future__ import annotations

import hashlib

import pytest

from trustlens.models import (
    Artifact,
    ArtifactModality,
    ClaimVerificationStatus,
    CoverageScope,
    DetectorDescriptor,
    DetectorSignal,
    DetectorStatus,
    SourcePlatform,
)
from trustlens.registry import (
    DetectorRegistry,
    DetectorResult,
    FinancialScamDetector,
    build_default_registry,
)


def _text_artifact(text: str) -> Artifact:
    return Artifact(
        artifact_id="art_001",
        case_id="case_001",
        modality=ArtifactModality.TEXT,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        content_text=text,
        source_platform=SourcePlatform.USER_SUBMISSION,
        coverage_scope=CoverageScope.GLOBAL_USER_SUBMITTED,
    )


def test_default_registry_runs_financial_scam_detector_with_unverified_claims() -> None:
    registry = build_default_registry()
    text = "Guaranteed returns of 5% daily. SEBI registration no. INZ000123456. Join our Telegram group."
    artifact = _text_artifact(text)

    results = registry.run_for_artifact(artifact)
    assert len(results) == 1
    result = results[0]
    assert result.signal.detector_status is DetectorStatus.AVAILABLE
    assert result.signal.calibrated is False
    assert result.signal.score is not None and result.signal.score > 0.0
    # Matches: "Guaranteed returns", "5% daily", "Join our Telegram group", and SEBI claim.
    assert len(result.evidence_items) == 4

    claim_items = [ev for ev in result.evidence_items if ev.claim_status is not None]
    assert len(claim_items) == 1
    assert claim_items[0].claim_status is ClaimVerificationStatus.UNVERIFIED_CLAIM
    assert claim_items[0].artifact_sha256 == artifact.sha256
    assert claim_items[0].anchor is not None and claim_items[0].anchor.span is not None
    span = claim_items[0].anchor.span
    assert text[span.start_char : span.end_char] == claim_items[0].excerpt
    assert result.metadata["checklist"]


def test_registry_honors_disabled_flag_and_rejects_duplicate_ids() -> None:
    registry = build_default_registry(disabled_ids={FinancialScamDetector.DETECTOR_ID})
    assert registry.descriptors()[0].status is DetectorStatus.DISABLED

    results = registry.run_for_artifact(_text_artifact("Guaranteed returns."))
    assert results[0].signal.detector_status is DetectorStatus.DISABLED
    assert results[0].signal.error_code == "disabled_by_flag"

    with pytest.raises(ValueError, match="already registered"):
        registry.register(FinancialScamDetector())


def test_registry_isolates_crashing_detector_and_degrades_safely() -> None:
    class BrokenDetector:
        def descriptor(self) -> DetectorDescriptor:
            return DetectorDescriptor(
                detector_id="broken-test-detector",
                display_name="Broken",
                modalities=[ArtifactModality.TEXT],
                status=DetectorStatus.AVAILABLE,
            )

        def analyze(self, artifact: Artifact) -> DetectorResult:
            raise RuntimeError("boom")

    registry = DetectorRegistry()
    registry.register(BrokenDetector())
    registry.register(FinancialScamDetector())

    results = registry.run_for_artifact(_text_artifact("Pay via gift card."))
    by_id = {r.signal.detector_id: r for r in results}
    assert by_id["broken-test-detector"].signal.detector_status is DetectorStatus.DEGRADED
    assert by_id["broken-test-detector"].signal.error_code == "RuntimeError"
    assert by_id["financial-scam-rules"].signal.detector_status is DetectorStatus.AVAILABLE
    assert len(by_id["financial-scam-rules"].evidence_items) == 1


def test_registry_skips_unavailable_optional_detector() -> None:
    class OptionalImageDetector:
        def descriptor(self) -> DetectorDescriptor:
            return DetectorDescriptor(
                detector_id="image-ocr-optional",
                display_name="Optional OCR",
                modalities=[ArtifactModality.IMAGE],
                status=DetectorStatus.UNAVAILABLE,
                requires_optional_extra="trustlens-vision",
            )

        def analyze(self, artifact: Artifact) -> DetectorResult:
            raise AssertionError("Should never be called when unavailable")

    registry = DetectorRegistry()
    registry.register(OptionalImageDetector())
    img = Artifact(
        artifact_id="art_img",
        case_id="case_001",
        modality=ArtifactModality.IMAGE,
        sha256="a" * 64,
    )
    results = registry.run_for_artifact(img)
    assert len(results) == 1
    assert isinstance(results[0].signal, DetectorSignal)
    assert results[0].signal.detector_status is DetectorStatus.UNAVAILABLE
    assert results[0].signal.error_code == "detector_unavailable"
