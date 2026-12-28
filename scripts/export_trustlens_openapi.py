"""Export the frozen TL-001 OpenAPI 3.1 contract for /v1/trustlens/*.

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

from fastapi import APIRouter, FastAPI, Query
from fastapi.responses import Response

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


def build_contract_app() -> FastAPI:
    """Build a schema-only FastAPI app defining the /v1/trustlens/* contract."""
    app = FastAPI(
        title="EasingAI TrustLens API",
        version="0.1.0",
        description=(
            "Contract-first OpenAPI 3.1 specification for EasingAI TrustLens "
            "(multimodal digital threat intelligence). Frozen in TL-001 so backend "
            "(TL-002..TL-010) and React dashboard (TL-012..TL-015) work proceeds in parallel. "
            "All optional/unknown fields preserve null instead of fabricating defaults."
        ),
        openapi_tags=[
            {
                "name": "trustlens-health",
                "description": "Module readiness and detector availability",
            },
            {
                "name": "trustlens-cases",
                "description": "Case creation, ingestion, and triage queue",
            },
            {
                "name": "trustlens-analysis",
                "description": "Pipeline status, evidence, and correlation graph",
            },
            {
                "name": "trustlens-reports",
                "description": "Explainable risk assessments and cited reports",
            },
            {
                "name": "trustlens-reviews",
                "description": "Human-in-the-loop review and append-only audit trail",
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

    @router.post("/cases", response_model=ThreatCase, status_code=201, tags=["trustlens-cases"])
    async def create_case(payload: CreateCaseRequest) -> ThreatCase:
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
    async def ingest_artifact(case_id: str, payload: ArtifactIngestRequest) -> Artifact:
        raise NotImplementedError

    @router.post(
        "/cases/{case_id}/analyze",
        response_model=CaseStatusResponse,
        status_code=202,
        tags=["trustlens-analysis"],
    )
    async def analyze_case(case_id: str) -> CaseStatusResponse:
        raise NotImplementedError

    @router.get(
        "/cases/{case_id}/status",
        response_model=CaseStatusResponse,
        tags=["trustlens-analysis"],
    )
    async def get_case_status(case_id: str) -> CaseStatusResponse:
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
    async def submit_review(case_id: str, payload: ReviewSubmitRequest) -> ReviewDecision:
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
