"""Modular detector protocol, registry, and TL-019 adapter (TL-003).

Detectors remain dependency-light and fail closed: missing optional extras
report ``DetectorStatus.UNAVAILABLE`` and feature-disabled detectors report
``DetectorStatus.DISABLED`` without crashing FastAPI startup.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

from trustlens.detectors.financial_scam import analyze_financial_text
from trustlens.models import (
    Artifact,
    ArtifactModality,
    ClaimVerificationStatus,
    DetectorDescriptor,
    DetectorSignal,
    DetectorStatus,
    EvidenceAnchor,
    EvidenceItem,
    SignalSeverity,
    TextSpan,
    ThreatCategory,
)

_SEVERITY_MAP: dict[str, SignalSeverity] = {
    "info": SignalSeverity.INFO,
    "low": SignalSeverity.LOW,
    "medium": SignalSeverity.MEDIUM,
    "high": SignalSeverity.HIGH,
    "critical": SignalSeverity.CRITICAL,
}

_SEVERITY_SCORE: dict[SignalSeverity, float] = {
    SignalSeverity.INFO: 0.1,
    SignalSeverity.LOW: 0.25,
    SignalSeverity.MEDIUM: 0.55,
    SignalSeverity.HIGH: 0.8,
    SignalSeverity.CRITICAL: 0.95,
}


@dataclass(frozen=True, slots=True)
class DetectorResult:
    """Output returned by one detector execution over a single artifact."""

    signal: DetectorSignal
    evidence_items: tuple[EvidenceItem, ...] = ()
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


class ModalityDetector(Protocol):
    """Protocol implemented by every TrustLens modality detector."""

    def descriptor(self) -> DetectorDescriptor:
        """Return static capability, status, and cost metadata."""

    def analyze(self, artifact: Artifact) -> DetectorResult:
        """Analyze one immutable artifact and emit anchored evidence + signal."""


class DetectorRegistry:
    """Registry managing modular TrustLens detectors with explicit feature flags."""

    def __init__(self, *, disabled_ids: set[str] | frozenset[str] = frozenset()) -> None:
        self._detectors: dict[str, ModalityDetector] = {}
        self._disabled_ids: frozenset[str] = frozenset(disabled_ids)

    def register(self, detector: ModalityDetector) -> None:
        """Register a detector; rejects duplicate ``detector_id`` entries."""
        desc = detector.descriptor()
        if desc.detector_id in self._detectors:
            raise ValueError(f"Detector already registered: {desc.detector_id}")
        self._detectors[desc.detector_id] = detector

    def get(self, detector_id: str) -> ModalityDetector:
        """Return a registered detector by ID or raise ``KeyError``."""
        return self._detectors[detector_id]

    def descriptors(self) -> list[DetectorDescriptor]:
        """Return all descriptors with feature-flag overrides applied."""
        items: list[DetectorDescriptor] = []
        for detector_id in sorted(self._detectors):
            desc = self._detectors[detector_id].descriptor()
            if detector_id in self._disabled_ids:
                desc = desc.model_copy(update={"status": DetectorStatus.DISABLED})
            items.append(desc)
        return items

    def for_modality(self, modality: ArtifactModality) -> list[ModalityDetector]:
        """Return registered detectors supporting the given modality."""
        return [
            self._detectors[detector_id]
            for detector_id in sorted(self._detectors)
            if modality in self._detectors[detector_id].descriptor().modalities
        ]

    def run_for_artifact(self, artifact: Artifact) -> list[DetectorResult]:
        """Execute eligible detectors for an artifact, isolating failures."""
        results: list[DetectorResult] = []
        for detector in self.for_modality(artifact.modality):
            desc = detector.descriptor()
            if desc.detector_id in self._disabled_ids:
                results.append(self._skipped_result(artifact, desc, DetectorStatus.DISABLED, "disabled_by_flag"))
                continue
            if desc.status in {DetectorStatus.UNAVAILABLE, DetectorStatus.DISABLED}:
                results.append(self._skipped_result(artifact, desc, desc.status, "detector_unavailable"))
                continue
            started = time.perf_counter()
            try:
                results.append(detector.analyze(artifact))
            except Exception as exc:  # noqa: BLE001 — isolate detector crashes per contract
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                results.append(
                    DetectorResult(
                        signal=DetectorSignal(
                            signal_id=f"sig_{uuid.uuid4().hex[:16]}",
                            case_id=artifact.case_id,
                            artifact_id=artifact.artifact_id,
                            detector_id=desc.detector_id,
                            model_name=desc.model_name,
                            model_version=desc.model_version,
                            detector_status=DetectorStatus.DEGRADED,
                            latency_ms=latency_ms,
                            error_code=type(exc).__name__,
                            rationale=f"Detector failed closed ({type(exc).__name__}); route to review.",
                        ),
                        warnings=(f"Detector {desc.detector_id} raised {type(exc).__name__}",),
                    )
                )
        return results

    @staticmethod
    def _skipped_result(
        artifact: Artifact,
        desc: DetectorDescriptor,
        status: DetectorStatus,
        error_code: str,
    ) -> DetectorResult:
        return DetectorResult(
            signal=DetectorSignal(
                signal_id=f"sig_{uuid.uuid4().hex[:16]}",
                case_id=artifact.case_id,
                artifact_id=artifact.artifact_id,
                detector_id=desc.detector_id,
                model_name=desc.model_name,
                model_version=desc.model_version,
                detector_status=status,
                error_code=error_code,
                rationale=f"Detector {desc.detector_id} skipped ({status.value}).",
            ),
            warnings=(f"Detector {desc.detector_id} skipped: {status.value}",),
        )


class FinancialScamDetector:
    """Offline CPU-only TL-019 detector wrapped in the TL-003 protocol."""

    DETECTOR_ID = "financial-scam-rules"
    MODEL_NAME = "trustlens-financial-scam-rules"
    MODEL_VERSION = "0.1.0"

    def descriptor(self) -> DetectorDescriptor:
        return DetectorDescriptor(
            detector_id=self.DETECTOR_ID,
            display_name="Investment & Financial Scam Indicator Pack",
            modalities=[ArtifactModality.TEXT],
            status=DetectorStatus.AVAILABLE,
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            requires_optional_extra=None,
            estimated_cost_usd=0.0,
            notes=(
                "Offline deterministic rule pack ($0). Regulatory claims always remain "
                "unverified_claim until an official registry adapter is connected."
            ),
        )

    def analyze(self, artifact: Artifact) -> DetectorResult:
        started = time.perf_counter()
        text = artifact.content_text or ""
        assessment = analyze_financial_text(text)
        evidence_items: list[EvidenceItem] = []

        highest_severity: SignalSeverity | None = None
        for finding in assessment.findings:
            sev = _SEVERITY_MAP.get(finding.severity.lower(), SignalSeverity.MEDIUM)
            if highest_severity is None or _SEVERITY_SCORE[sev] > _SEVERITY_SCORE[highest_severity]:
                highest_severity = sev
            evidence_items.append(
                EvidenceItem(
                    evidence_id=f"ev_{uuid.uuid4().hex[:16]}",
                    case_id=artifact.case_id,
                    artifact_id=artifact.artifact_id,
                    artifact_sha256=artifact.sha256,
                    modality=artifact.modality,
                    detector_id=self.DETECTOR_ID,
                    model_name=self.MODEL_NAME,
                    model_version=self.MODEL_VERSION,
                    summary=finding.explanation,
                    excerpt=finding.matched_text,
                    anchor=EvidenceAnchor(
                        span=TextSpan(start_char=finding.start_char, end_char=finding.end_char)
                    ),
                    raw_attributes={"rule_id": finding.rule_id, "category": finding.category},
                )
            )

        for claim in assessment.regulatory_claims:
            evidence_items.append(
                EvidenceItem(
                    evidence_id=f"ev_{uuid.uuid4().hex[:16]}",
                    case_id=artifact.case_id,
                    artifact_id=artifact.artifact_id,
                    artifact_sha256=artifact.sha256,
                    modality=artifact.modality,
                    detector_id=self.DETECTOR_ID,
                    model_name=self.MODEL_NAME,
                    model_version=self.MODEL_VERSION,
                    summary=(
                        f"Self-declared {claim.regulator} identifier ({claim.identifier}) "
                        "is unverified; verify on the official regulator register."
                    ),
                    excerpt=claim.matched_text,
                    anchor=EvidenceAnchor(
                        span=TextSpan(start_char=claim.start_char, end_char=claim.end_char)
                    ),
                    claim_status=ClaimVerificationStatus.UNVERIFIED_CLAIM,
                    raw_attributes={
                        "regulator": claim.regulator,
                        "identifier": claim.identifier,
                        "status": claim.status,
                    },
                )
            )

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        signal_score = _SEVERITY_SCORE[highest_severity] if highest_severity is not None else None
        signal = DetectorSignal(
            signal_id=f"sig_{uuid.uuid4().hex[:16]}",
            case_id=artifact.case_id,
            artifact_id=artifact.artifact_id,
            detector_id=self.DETECTOR_ID,
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            detector_status=DetectorStatus.AVAILABLE,
            category=ThreatCategory.PHISHING if highest_severity is not None else None,
            severity=highest_severity,
            score=signal_score,
            calibrated=False,
            rationale=(
                f"Matched {len(assessment.findings)} risk indicator(s) and "
                f"{len(assessment.regulatory_claims)} unverified regulatory claim(s)."
                if (assessment.findings or assessment.regulatory_claims)
                else "No financial-scam indicator rules matched."
            ),
            evidence_ids=[ev.evidence_id for ev in evidence_items],
            latency_ms=latency_ms,
        )
        return DetectorResult(
            signal=signal,
            evidence_items=tuple(evidence_items),
            metadata={
                "checklist": list(assessment.checklist),
                "disclaimer": assessment.disclaimer,
            },
        )


def build_default_registry(
    *, disabled_ids: set[str] | frozenset[str] = frozenset()
) -> DetectorRegistry:
    """Create a default CPU-only ($0) TrustLens detector registry."""
    registry = DetectorRegistry(disabled_ids=disabled_ids)
    registry.register(FinancialScamDetector())
    return registry
