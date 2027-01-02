"""Stable Pydantic v2 data contracts for EasingAI TrustLens (TL-001).

All optional, uncomputed, or unknown metadata fields deliberately default to
``None`` (JSON ``null``) so downstream detectors, correlation logic, and the
React dashboard never mistake fabricated defaults for verified facts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
NonEmptyId = Annotated[str, StringConstraints(min_length=1, max_length=128)]


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class ArtifactModality(StrEnum):
    TEXT = "text"
    URL = "url"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"


class ThreatCategory(StrEnum):
    PHISHING = "phishing"
    BRAND_IMPERSONATION = "brand_impersonation"
    SYNTHETIC_MEDIA = "synthetic_media"
    MANIPULATED_DOCUMENT_IMAGE = "manipulated_document_image"
    VOICE_CLONE_INDICATOR = "voice_clone_indicator"
    COORDINATED_CROSS_MODAL_DECEPTION = "coordinated_cross_modal_deception"
    BENIGN = "benign"
    OTHER = "other"


class CaseStatus(StrEnum):
    CREATED = "created"
    QUEUED = "queued"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    ABSTAINED = "abstained"
    FAILED = "failed"


class DetectorStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class EntityType(StrEnum):
    DOMAIN = "domain"
    URL = "url"
    EMAIL = "email"
    PHONE = "phone"
    IP_ADDRESS = "ip_address"
    BRAND = "brand"
    HANDLE = "handle"
    CRYPTO_ADDRESS = "crypto_address"
    FILE_HASH = "file_hash"
    PERSON = "person"
    ORGANIZATION = "organization"
    OTHER = "other"


class SignalSeverity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskLevel(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CorrelationRelation(StrEnum):
    SHARED_ENTITY = "shared_entity"
    SHARED_IOC = "shared_ioc"
    CROSS_MODAL_REFERENCE = "cross_modal_reference"
    BRAND_MISMATCH = "brand_mismatch"
    TEMPORAL_ALIGNMENT = "temporal_alignment"
    CONTRADICTING_SIGNAL = "contradicting_signal"
    DERIVED_FROM = "derived_from"


class ReviewState(StrEnum):
    PENDING_REVIEW = "pending_review"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    ESCALATED = "escalated"
    DISMISSED = "dismissed"
    MORE_INFO_REQUIRED = "more_info_required"


class ReviewAction(StrEnum):
    APPROVE = "approve"
    ESCALATE = "escalate"
    DISMISS = "dismiss"
    OVERRIDE = "override"
    REQUEST_MORE_INFO = "request_more_info"


class SourcePlatform(StrEnum):
    """Canonical origin platform for submitted or API-ingested artifacts."""

    USER_SUBMISSION = "user_submission"
    META_AD_LIBRARY = "meta_ad_library"
    INSTAGRAM_GRAPH = "instagram_graph"
    WEB_URL = "web_url"
    EMAIL = "email"
    MESSAGING = "messaging"
    OTHER = "other"


class CoverageScope(StrEnum):
    """Explicit legal/API coverage scope so partial platform visibility is never hidden."""

    GLOBAL_USER_SUBMITTED = "global_user_submitted"
    UK_EU_COMMERCIAL_1Y = "uk_eu_commercial_1y"
    GLOBAL_POLITICAL_ISSUE_7Y = "global_political_issue_7y"
    IG_BUSINESS_DISCOVERY = "ig_business_discovery"
    IG_HASHTAG_30_PER_7D = "ig_hashtag_30_per_7d"
    UNKNOWN = "unknown"


class ClaimVerificationStatus(StrEnum):
    """Fail-closed verification status for regulatory or authority claims."""

    UNVERIFIED_CLAIM = "unverified_claim"
    VERIFIED_OFFICIAL_REGISTRY = "verified_official_registry"
    CONTRADICTED = "contradicted"
    INCONCLUSIVE = "inconclusive"
    NOT_APPLICABLE = "not_applicable"


class TextSpan(BaseModel):
    """Zero-based character offsets within extracted or submitted text."""

    model_config = ConfigDict(frozen=True)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)

    @model_validator(mode="after")
    def _validate_bounds(self) -> TextSpan:
        if self.end_char < self.start_char:
            raise ValueError("end_char must be greater than or equal to start_char")
        return self


class BoundingBox(BaseModel):
    """Normalized or pixel bounding box within an image or video keyframe."""

    model_config = ConfigDict(frozen=True)
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    normalized: bool = Field(
        default=True,
        description="True when coordinates are in [0, 1]; False when in pixels.",
    )
    frame_index: int | None = Field(default=None, ge=0)


class TimestampRange(BaseModel):
    """Millisecond range within an audio or video artifact."""

    model_config = ConfigDict(frozen=True)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _validate_bounds(self) -> TimestampRange:
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms must be greater than or equal to start_ms")
        return self


class EvidenceAnchor(BaseModel):
    """Modality-specific locator tying evidence directly back to an artifact."""

    model_config = ConfigDict(frozen=True)
    span: TextSpan | None = None
    bbox: BoundingBox | None = None
    timestamp: TimestampRange | None = None


class Artifact(BaseModel):
    """Immutable record for a submitted text, URL, image, audio, or video artifact."""

    model_config = ConfigDict(frozen=True)
    artifact_id: NonEmptyId
    case_id: NonEmptyId
    modality: ArtifactModality
    sha256: Sha256Hex
    filename: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=128)
    byte_size: int | None = Field(default=None, ge=0)
    source_url: HttpUrl | None = None
    content_text: str | None = Field(
        default=None,
        max_length=200_000,
        description="Submitted raw text (treated as untrusted data; never executed).",
    )
    parent_artifact_id: NonEmptyId | None = None
    storage_ref: str | None = Field(default=None, max_length=512)
    source_platform: SourcePlatform | None = None
    external_id: str | None = Field(
        default=None,
        max_length=256,
        description="Upstream platform identifier (e.g., Meta Ad Library ID or IG media ID).",
    )
    coverage_scope: CoverageScope | None = None
    ingested_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceItem(BaseModel):
    """Frozen, hash-anchored evidentiary excerpt or observation from a detector."""

    model_config = ConfigDict(frozen=True)
    evidence_id: NonEmptyId
    case_id: NonEmptyId
    artifact_id: NonEmptyId
    artifact_sha256: Sha256Hex
    modality: ArtifactModality
    detector_id: NonEmptyId
    model_name: str | None = Field(default=None, max_length=200)
    model_version: str | None = Field(default=None, max_length=128)
    summary: str = Field(min_length=1, max_length=2000)
    excerpt: str | None = Field(default=None, max_length=4000)
    anchor: EvidenceAnchor | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    claim_status: ClaimVerificationStatus | None = None
    raw_attributes: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class EntityIOC(BaseModel):
    """Extracted entity or indicator of compromise normalized across modalities."""

    model_config = ConfigDict(frozen=True)
    entity_id: NonEmptyId
    case_id: NonEmptyId
    entity_type: EntityType
    raw_value: str = Field(min_length=1, max_length=2048)
    normalized_value: str | None = Field(default=None, max_length=2048)
    artifact_ids: list[NonEmptyId] = Field(min_length=1)
    evidence_ids: list[NonEmptyId] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_defanged: bool = False


class DetectorSignal(BaseModel):
    """Immutable detector output linked to supporting evidence items."""

    model_config = ConfigDict(frozen=True)
    signal_id: NonEmptyId
    case_id: NonEmptyId
    artifact_id: NonEmptyId
    detector_id: NonEmptyId
    model_name: str | None = Field(default=None, max_length=200)
    model_version: str | None = Field(default=None, max_length=128)
    detector_status: DetectorStatus
    category: ThreatCategory | None = None
    severity: SignalSeverity | None = None
    score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Uncalibrated heuristic or model signal score in [0, 1]; null if unavailable.",
    )
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    calibrated: bool = False
    rationale: str | None = Field(default=None, max_length=2000)
    evidence_ids: list[NonEmptyId] = Field(default_factory=list)
    latency_ms: float | None = Field(default=None, ge=0.0)
    error_code: str | None = Field(default=None, max_length=128)
    created_at: datetime = Field(default_factory=utc_now)


class CorrelationLink(BaseModel):
    """Explicit graph edge connecting artifacts, entities, or signals across modalities."""

    model_config = ConfigDict(frozen=True)
    link_id: NonEmptyId
    case_id: NonEmptyId
    relation: CorrelationRelation
    source_id: NonEmptyId
    target_id: NonEmptyId
    source_modality: ArtifactModality | None = None
    target_modality: ArtifactModality | None = None
    weight: float | None = Field(default=None, ge=0.0, le=1.0)
    explanation: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[NonEmptyId] = Field(default_factory=list)
    entity_ids: list[NonEmptyId] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class ScoreContribution(BaseModel):
    """Explainable breakdown entry showing how a signal contributed to risk."""

    model_config = ConfigDict(frozen=True)
    signal_id: NonEmptyId
    detector_id: NonEmptyId
    category: ThreatCategory | None = None
    raw_score: float | None = Field(default=None, ge=0.0, le=1.0)
    weight: float = Field(ge=0.0)
    weighted_contribution: float | None = Field(default=None, ge=0.0)
    reason: str = Field(min_length=1, max_length=500)


class RiskAssessment(BaseModel):
    """Immutable automated risk assessment with explicit uncertainty and abstention."""

    model_config = ConfigDict(frozen=True)
    assessment_id: NonEmptyId
    case_id: NonEmptyId
    risk_score: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Composite risk score [0, 100]; null when abstained or insufficient coverage.",
    )
    risk_level: RiskLevel | None = None
    primary_category: ThreatCategory | None = None
    detected_categories: list[ThreatCategory] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    calibrated: bool = False
    abstained: bool
    review_required: bool
    uncertainty_reasons: list[str] = Field(default_factory=list)
    coverage_modalities: list[ArtifactModality] = Field(default_factory=list)
    unavailable_modalities: list[ArtifactModality] = Field(default_factory=list)
    score_contributions: list[ScoreContribution] = Field(default_factory=list)
    supporting_evidence_ids: list[NonEmptyId] = Field(default_factory=list)
    scorer_version: str = Field(min_length=1, max_length=64)
    assessed_at: datetime = Field(default_factory=utc_now)


class ReviewDecision(BaseModel):
    """Append-only human-in-the-loop review entry; never mutates automated records."""

    model_config = ConfigDict(frozen=True)
    decision_id: NonEmptyId
    case_id: NonEmptyId
    reviewer_id: NonEmptyId
    action: ReviewAction
    previous_review_state: ReviewState | None = None
    new_review_state: ReviewState
    override_risk_level: RiskLevel | None = None
    override_category: ThreatCategory | None = None
    rationale: str = Field(min_length=1, max_length=4000)
    referenced_evidence_ids: list[NonEmptyId] = Field(default_factory=list)
    assessment_id: NonEmptyId | None = None
    decided_at: datetime = Field(default_factory=utc_now)


class ThreatCase(BaseModel):
    """Aggregate case representation preserving automated vs. human-reviewed states."""

    model_config = ConfigDict(frozen=True)
    case_id: NonEmptyId
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    submitted_by: str | None = Field(default=None, max_length=128)
    status: CaseStatus = CaseStatus.CREATED
    review_state: ReviewState = ReviewState.PENDING_REVIEW
    tags: list[str] = Field(default_factory=list, max_length=50)
    artifacts: list[Artifact] = Field(default_factory=list)
    entities: list[EntityIOC] = Field(default_factory=list)
    signals: list[DetectorSignal] = Field(default_factory=list)
    correlations: list[CorrelationLink] = Field(default_factory=list)
    latest_assessment: RiskAssessment | None = None
    latest_review_decision: ReviewDecision | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# API Request / Response Contracts (/v1/trustlens/*)
# ---------------------------------------------------------------------------


class CreateCaseRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    submitted_by: str | None = Field(default=None, max_length=128)
    tags: list[str] = Field(default_factory=list, max_length=50)


class ArtifactIngestRequest(BaseModel):
    """JSON intake for text/URL artifacts (binary uploads use multipart in TL-002)."""

    modality: ArtifactModality
    content_text: str | None = Field(default=None, max_length=200_000)
    source_url: HttpUrl | None = None
    filename: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=128)
    source_platform: SourcePlatform | None = None
    external_id: str | None = Field(default=None, max_length=256)
    coverage_scope: CoverageScope | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_payload(self) -> ArtifactIngestRequest:
        if self.modality is ArtifactModality.TEXT and not self.content_text:
            raise ValueError("content_text is required for text artifacts")
        if self.modality is ArtifactModality.URL and self.source_url is None:
            raise ValueError("source_url is required for url artifacts")
        return self


class CaseSummary(BaseModel):
    model_config = ConfigDict(frozen=True)
    case_id: NonEmptyId
    title: str
    status: CaseStatus
    review_state: ReviewState
    artifact_count: int = Field(ge=0)
    modalities: list[ArtifactModality] = Field(default_factory=list)
    risk_score: float | None = Field(default=None, ge=0.0, le=100.0)
    risk_level: RiskLevel | None = None
    primary_category: ThreatCategory | None = None
    abstained: bool | None = None
    review_required: bool | None = None
    created_at: datetime
    updated_at: datetime


class CaseListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[CaseSummary] = Field(default_factory=list)


class DetectorRunSummary(BaseModel):
    model_config = ConfigDict(frozen=True)
    detector_id: NonEmptyId
    modality: ArtifactModality
    status: DetectorStatus
    latency_ms: float | None = Field(default=None, ge=0.0)
    error_code: str | None = None


class CaseStatusResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    case_id: NonEmptyId
    status: CaseStatus
    review_state: ReviewState
    abstained: bool | None = None
    review_required: bool | None = None
    detector_runs: list[DetectorRunSummary] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    updated_at: datetime


class EvidenceListResponse(BaseModel):
    case_id: NonEmptyId
    total: int = Field(ge=0)
    items: list[EvidenceItem] = Field(default_factory=list)


class CorrelationGraphResponse(BaseModel):
    case_id: NonEmptyId
    artifacts: list[Artifact] = Field(default_factory=list)
    entities: list[EntityIOC] = Field(default_factory=list)
    signals: list[DetectorSignal] = Field(default_factory=list)
    links: list[CorrelationLink] = Field(default_factory=list)


class ThreatReportResponse(BaseModel):
    """Evidence-cited investigation report (automated assessment + human overlay)."""

    model_config = ConfigDict(frozen=True)
    case_id: NonEmptyId
    title: str
    status: CaseStatus
    review_state: ReviewState
    assessment: RiskAssessment | None = None
    latest_review_decision: ReviewDecision | None = None
    summary: str | None = None
    key_findings: list[str] = Field(default_factory=list)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    entities: list[EntityIOC] = Field(default_factory=list)
    correlations: list[CorrelationLink] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=utc_now)


class ReviewSubmitRequest(BaseModel):
    reviewer_id: NonEmptyId
    action: ReviewAction
    override_risk_level: RiskLevel | None = None
    override_category: ThreatCategory | None = None
    rationale: str = Field(min_length=1, max_length=4000)
    referenced_evidence_ids: list[NonEmptyId] = Field(default_factory=list)


class ReviewHistoryResponse(BaseModel):
    case_id: NonEmptyId
    total: int = Field(ge=0)
    latest_decision: ReviewDecision | None = None
    items: list[ReviewDecision] = Field(default_factory=list)


class DetectorDescriptor(BaseModel):
    model_config = ConfigDict(frozen=True)
    detector_id: NonEmptyId
    display_name: str
    modalities: list[ArtifactModality]
    status: DetectorStatus
    model_name: str | None = None
    model_version: str | None = None
    requires_optional_extra: str | None = None
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    notes: str | None = None


class DetectorListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[DetectorDescriptor] = Field(default_factory=list)


class TrustLensHealthResponse(BaseModel):
    status: str
    module_version: str
    available_detectors: int = Field(ge=0)
    unavailable_detectors: int = Field(ge=0)
    paid_providers_allowed: bool = False
    daily_spend_ceiling_usd: float = Field(default=0.0, ge=0.0)
