"""Export the frozen TL-001 OpenAPI 3.1 contract for /v1/trustlens/*.

Includes streaming (SSE / NDJSON), MCP tool manifest, inbound/outbound webhooks,
and active adapter discovery endpoints so backend and React/voice clients can
build in parallel against one contract.

Usage:
    python scripts/export_trustlens_openapi.py
    python scripts/export_trustlens_openapi.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, Header, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from easingai_core.types import (
    AdapterDescriptor,
    McpToolSpec,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StreamEvent,
    WebhookEnvelope,
    WebhookSubscription,
)
from trustlens.models import (
    Artifact,
    ArtifactIngestRequest,
    CaseListResponse,
    CaseStatus,
    CaseStatusResponse,
    CorrelationGraphResponse,
    CreateCaseRequest,
    DetectorListResponse,
    EvidenceListResponse,
    ReviewDecision,
    ReviewHistoryResponse,
    ReviewState,
    ReviewSubmitRequest,
    ThreatCase,
    ThreatReportResponse,
    TrustLensHealthResponse,
)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parent.parent / "docs" / "openapi" / "trustlens-openapi.json"
)


class WebhookSubscriptionCreateRequest(BaseModel):
    target_url: HttpUrl
    event_types: list[str] = Field(min_length=1)
    secret_ref: str | None = Field(default=None, max_length=256)


class WebhookSubscriptionListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[WebhookSubscription] = Field(default_factory=list)


class WebhookAcceptedResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    accepted: bool = True
    event_id: str
    status: str = "queued"


class McpToolListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[McpToolSpec] = Field(default_factory=list)


class AdapterListResponse(BaseModel):
    total: int = Field(ge=0)
    items: list[AdapterDescriptor] = Field(default_factory=list)


class PricingPolicyResponse(BaseModel):
    provider_profile: str
    switching_mode: str
    allow_paid_adapters: bool
    max_daily_spend_usd: float = Field(ge=0.0)
    max_call_cost_usd: float | None = Field(default=None, ge=0.0)
    total_ports: int = Field(ge=0)
    registered_adapters: int = Field(ge=0)
    adapters_by_capability_and_tier: dict[str, dict[str, list[str]]] = Field(default_factory=dict)


def build_contract_app() -> FastAPI:
    """Build a schema-only FastAPI app defining the /v1/trustlens/* contract."""
    app = FastAPI(
        title="EasingAI TrustLens API",
        version="0.3.0",
        description=(
            "Contract-first OpenAPI 3.1 specification for EasingAI TrustLens "
            "(multimodal digital threat intelligence). Supports streaming-first SSE/NDJSON "
            "updates, MCP tool discovery, HMAC-signed inbound/outbound webhooks, "
            "presigned direct media uploads, STIX 2.1 export, and free/hybrid/priced "
            "hexagonal adapter switching. All optional/unknown fields preserve null."
        ),
        openapi_tags=[
            {
                "name": "trustlens-health",
                "description": "Module readiness, detectors, and active adapter descriptors",
            },
            {
                "name": "trustlens-cases",
                "description": "Case creation, ingestion, and triage queue",
            },
            {
                "name": "trustlens-analysis",
                "description": "Pipeline status, SSE streaming, evidence, and correlation graph",
            },
            {
                "name": "trustlens-reports",
                "description": "Explainable risk assessments and cited reports",
            },
            {
                "name": "trustlens-reviews",
                "description": "Human-in-the-loop review and append-only audit trail",
            },
            {
                "name": "trustlens-connectivity",
                "description": "MCP tool manifest and HMAC-SHA256 inbound/outbound webhooks",
            },
        ],
    )
    router = APIRouter(prefix="/v1/trustlens")

    @router.get("/health", response_model=TrustLensHealthResponse, tags=["trustlens-health"])
    async def trustlens_health() -> TrustLensHealthResponse:
        raise NotImplementedError

    @router.get("/detectors", response_model=DetectorListResponse, tags=["trustlens-health"])
    async def list_detectors() -> DetectorListResponse:
        raise NotImplementedError

    @router.get("/adapters", response_model=AdapterListResponse, tags=["trustlens-health"])
    async def list_adapters() -> AdapterListResponse:
        raise NotImplementedError

    @router.post("/cases", response_model=ThreatCase, status_code=201, tags=["trustlens-cases"])
    async def create_case(
        payload: CreateCaseRequest,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> ThreatCase:
        raise NotImplementedError

    @router.get("/cases", response_model=CaseListResponse, tags=["trustlens-cases"])
    async def list_cases(
        status: Annotated[CaseStatus | None, Query()] = None,
        review_state: Annotated[ReviewState | None, Query()] = None,
        only_review_required: bool = Query(default=False),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> CaseListResponse:
        raise NotImplementedError

    @router.get("/cases/{case_id}", response_model=ThreatCase, tags=["trustlens-cases"])
    async def get_case(case_id: str) -> ThreatCase:
        raise NotImplementedError

    @router.post(
        "/cases/{case_id}/artifacts",
        response_model=Artifact,
        status_code=201,
        tags=["trustlens-cases"],
    )
    async def ingest_artifact(
        case_id: str,
        payload: ArtifactIngestRequest,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Artifact:
        raise NotImplementedError

    @router.post(
        "/cases/{case_id}/analyze",
        response_model=CaseStatusResponse,
        status_code=202,
        tags=["trustlens-analysis"],
    )
    async def analyze_case(
        case_id: str,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> CaseStatusResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/status",
        response_model=CaseStatusResponse,
        tags=["trustlens-analysis"],
    )
    async def get_case_status(case_id: str) -> CaseStatusResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/stream",
        response_model=StreamEvent,
        responses={
            200: {
                "description": "Server-Sent Events (SSE) stream of StreamEvent frames.",
                "content": {
                    "text/event-stream": {"schema": {"type": "string"}},
                    "application/x-ndjson": {
                        "schema": {"$ref": "#/components/schemas/StreamEvent"}
                    },
                },
            }
        },
        tags=["trustlens-analysis"],
    )
    async def stream_case_events(
        case_id: str,
        last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    ) -> StreamEvent:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/evidence",
        response_model=EvidenceListResponse,
        tags=["trustlens-analysis"],
    )
    async def get_case_evidence(
        case_id: str,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> EvidenceListResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/graph",
        response_model=CorrelationGraphResponse,
        tags=["trustlens-analysis"],
    )
    async def get_correlation_graph(case_id: str) -> CorrelationGraphResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/report",
        response_model=ThreatReportResponse,
        responses={200: {"content": {"text/markdown": {"schema": {"type": "string"}}}}},
        tags=["trustlens-reports"],
    )
    async def get_case_report(
        case_id: str,
        output_format: Annotated[str, Query(alias="format", pattern=r"^(json|markdown)$")] = "json",
    ) -> ThreatReportResponse | Response:
        raise NotImplementedError

    @router.post(
        "/cases/{case_id}/reviews",
        response_model=ReviewDecision,
        status_code=201,
        tags=["trustlens-reviews"],
    )
    async def submit_review(
        case_id: str,
        payload: ReviewSubmitRequest,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> ReviewDecision:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/reviews",
        response_model=ReviewHistoryResponse,
        tags=["trustlens-reviews"],
    )
    async def get_review_history(
        case_id: str,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> ReviewHistoryResponse:
        raise NotImplementedError

    @router.get(
        "/mcp/tools",
        response_model=McpToolListResponse,
        tags=["trustlens-connectivity"],
    )
    async def list_mcp_tools() -> McpToolListResponse:
        raise NotImplementedError

    @router.post(
        "/webhooks/subscriptions",
        response_model=WebhookSubscription,
        status_code=201,
        tags=["trustlens-connectivity"],
    )
    async def create_webhook_subscription(
        payload: WebhookSubscriptionCreateRequest,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> WebhookSubscription:
        raise NotImplementedError

    @router.get(
        "/webhooks/subscriptions",
        response_model=WebhookSubscriptionListResponse,
        tags=["trustlens-connectivity"],
    )
    async def list_webhook_subscriptions() -> WebhookSubscriptionListResponse:
        raise NotImplementedError

    @router.post(
        "/webhooks/inbound/{source}",
        response_model=WebhookAcceptedResponse,
        status_code=202,
        tags=["trustlens-connectivity"],
    )
    async def receive_inbound_webhook(
        source: str,
        payload: WebhookEnvelope,
        x_easingai_signature_256: Annotated[
            str | None, Header(alias="X-EasingAI-Signature-256")
        ] = None,
        x_easingai_timestamp: Annotated[str | None, Header(alias="X-EasingAI-Timestamp")] = None,
    ) -> WebhookAcceptedResponse:
        raise NotImplementedError

    @router.get(
        "/providers/pricing-policy",
        response_model=PricingPolicyResponse,
        tags=["trustlens-health"],
    )
    async def get_pricing_policy() -> PricingPolicyResponse:
        raise NotImplementedError

    @router.post(
        "/cases/{case_id}/artifacts/upload-url",
        response_model=PresignedUploadResponse,
        status_code=201,
        tags=["trustlens-cases"],
    )
    async def create_presigned_upload_url(
        case_id: str,
        payload: PresignedUploadRequest,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> PresignedUploadResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/export/stix",
        response_model=dict[str, Any],
        tags=["trustlens-reports"],
    )
    async def export_stix_bundle(case_id: str) -> dict[str, Any]:
        raise NotImplementedError

    app.include_router(router)
    return app


def render_openapi_json() -> str:
    schema: dict[str, Any] = build_contract_app().openapi()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export TrustLens OpenAPI 3.1 contract JSON.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Destination path for OpenAPI JSON file.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail if the existing contract file differs from generated schema.",
    )
    args = parser.parse_args(argv)
    rendered = render_openapi_json()
    if args.check:
        if not args.output.is_file():
            print(f"Missing OpenAPI contract: {args.output}", file=sys.stderr)
            return 1
        existing = args.output.read_text(encoding="utf-8")
        if existing != rendered:
            print(
                f"OpenAPI contract drift detected at {args.output}. "
                "Run: python scripts/export_trustlens_openapi.py",
                file=sys.stderr,
            )
            return 1
        print(f"OpenAPI contract up to date: {args.output}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote OpenAPI contract: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
