"""FastAPI application for EDIF."""
from __future__ import annotations

import asyncio
import hmac
import ipaddress
import logging
import os
import re
import socket
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from edif.budget import BudgetRejected
from edif.config import Settings
from edif.digest import build_signal_digest, render_digest_markdown
from edif.evidence_verification import OpportunityAnalysisResponse
from edif.models import (
    FetchRequest,
    FetchResponse,
    NormalizeRequest,
    NormalizeResponse,
    Opportunity,
    ProviderMetadata,
    ProviderOperation,
    SearchRequest,
    SearchResponse,
    utc_now,
)
from edif.observability import JsonLogFormatter, MetricsRegistry, log_event
from edif.opportunity_store import (
    CommandCenterIngestRequest,
    CommandCenterIngestResponse,
    CommandCenterListResponse,
    ReviewActionRequest,
    ReviewAuditEntry,
    ReviewState,
    SQLiteOpportunityStore,
    SourceOrigin,
    StoredOpportunity,
    resolve_timezone,
)
from edif.providers.empty import EmptyDemoProvider
from edif.providers.tinyfish import TinyFishSearchProvider
from edif.registry import ProviderNotFound, ProviderRegistry
from edif.relevance import FitAssessment, OrganizationProfile, score_opportunity_fit
from edif.resilience import CircuitBreakerRegistry, CircuitOpenError
from edif.service import SearchService
from edif.signal_radar import analyze_opportunities, normalize_opportunities
from edif.sqlite_budget import SQLiteSpendLedger
from edif.trust_policy import TrustPolicy


class FitScoreRequest(BaseModel):
    profile: OrganizationProfile
    items: list[Opportunity] = Field(default_factory=list, max_length=500)


class FitScoreResponse(BaseModel):
    total: int
    assessments: list[FitAssessment]


async def _resolve_host_addresses(host: str, port: int) -> set[str]:
    """Resolve a hostname to raw IP strings via the running event loop."""
    loop = asyncio.get_running_loop()
    records = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return {str(record[4][0]) for record in records}


async def _validate_public_destination(host: str, port: int) -> None:
    """Reject hostnames that resolve to any non-global address.

    This preflight cannot eliminate DNS-rebinding TOCTOU or redirect risks;
    the downstream provider must pin/revalidate destinations independently.
    """
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        try:
            addresses = await _resolve_host_addresses(host, port)
        except OSError as exc:
            raise HTTPException(
                status_code=400, detail="Hostname could not be safely resolved"
            ) from exc
    else:
        addresses = {str(literal)}

    if not addresses:
        raise HTTPException(status_code=400, detail="Hostname returned no addresses")
    for raw_address in addresses:
        try:
            address = ipaddress.ip_address(raw_address)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail="Hostname returned an invalid address"
            ) from exc
        if not address.is_global:
            raise HTTPException(
                status_code=400, detail="Hostname resolves to a non-public IP address"
            )


def _build_trust_policy(cfg: Settings) -> TrustPolicy:
    return TrustPolicy(
        official_domains=cfg.official_domains,
        verified_aggregator_domains=cfg.verified_aggregator_domains,
        community_domains=cfg.community_domains,
        min_confidence_without_review=cfg.min_confidence_without_review,
    )


settings = Settings.from_env()
trust_policy = _build_trust_policy(settings)
logger = logging.getLogger("edif")
logger.setLevel(settings.log_level)
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(JsonLogFormatter())
    logger.addHandler(_handler)
    logger.propagate = False

registry = ProviderRegistry()
tinyfish_provider = TinyFishSearchProvider.from_env()
if tinyfish_provider is not None:
    registry.register(tinyfish_provider)
registry.register(EmptyDemoProvider())
ledger = SQLiteSpendLedger(os.getenv("EDIF_USAGE_DB_PATH", "data/edif_usage.sqlite3"))
opportunity_store = SQLiteOpportunityStore(
    os.getenv("EDIF_OPPORTUNITIES_DB_PATH", "data/edif_opportunities.sqlite3")
)
metrics = MetricsRegistry()
circuit_breakers = CircuitBreakerRegistry(
    failure_threshold=settings.circuit_breaker_failure_threshold,
    recovery_seconds=settings.circuit_breaker_recovery_seconds,
)
search_service = SearchService(
    registry,
    settings,
    ledger,
    metrics=metrics,
    circuit_breakers=circuit_breakers,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    log_event(
        logger,
        logging.INFO,
        "edif_started",
        environment=settings.environment,
        providers=len(registry.list_metadata()),
    )
    yield
    log_event(logger, logging.INFO, "edif_stopped")


app = FastAPI(
    title="EasingAI EDIF API",
    version="0.1.0",
    description=(
        "Provider-neutral data intelligence API. "
        "External providers are disabled until verified."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def request_context(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    candidate_request_id = request.headers.get("x-request-id", "")
    request_id = (
        candidate_request_id
        if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", candidate_request_id)
        else str(uuid4())
    )
    is_health = request.url.path in {"/health/live", "/health/ready"}
    configured_key = os.getenv("EDIF_API_KEY", "").strip()

    if settings.environment.lower() == "production" and not configured_key and not is_health:
        metrics.record_http_request(request.method, request.url.path, 503)
        return JSONResponse(
            status_code=503,
            content={
                "detail": "API authentication is not configured",
                "code": "auth_not_configured",
            },
            headers={"x-request-id": request_id},
        )

    if configured_key and not is_health:
        authorization = request.headers.get("authorization", "")
        scheme, separator, supplied_key = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not supplied_key
            or supplied_key != supplied_key.strip()
            or not hmac.compare_digest(supplied_key, configured_key)
        ):
            metrics.record_http_request(request.method, request.url.path, 401)
            return JSONResponse(
                status_code=401,
                content={"detail": "Valid bearer token required", "code": "unauthorized"},
                headers={"x-request-id": request_id},
            )

    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000
    response.headers["x-request-id"] = request_id
    metrics.record_http_request(request.method, request.url.path, response.status_code)
    log_event(
        logger,
        logging.INFO,
        "http_request",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round(duration_ms, 3),
    )
    return response


@app.exception_handler(BudgetRejected)
async def budget_rejected_handler(_: Request, exc: BudgetRejected) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content={"detail": str(exc), "code": "provider_budget_rejected"},
    )


@app.exception_handler(ProviderNotFound)
async def provider_not_found_handler(_: Request, exc: ProviderNotFound) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": str(exc), "code": "provider_not_found"},
    )


@app.exception_handler(CircuitOpenError)
async def circuit_open_handler(_: Request, exc: CircuitOpenError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc), "code": "provider_circuit_open"},
    )


@app.get("/health/live", tags=["health"])
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready", tags=["health"])
async def readiness() -> dict[str, object]:
    providers = registry.list_metadata()
    return {
        "status": "ready",
        "registered_providers": len(providers),
        "enabled_providers": sum(provider.enabled for provider in providers),
    }


@app.get("/v1/providers", tags=["providers"])
async def list_providers() -> list[ProviderMetadata]:
    return registry.list_metadata()


@app.post("/v1/search", response_model=SearchResponse, tags=["search"])
async def search(payload: SearchRequest, http_request: Request) -> SearchResponse:
    request_id = http_request.state.request_id
    try:
        return await search_service.search(payload, request_id=request_id)
    except (BudgetRejected, ProviderNotFound, CircuitOpenError):
        raise
    except TimeoutError as exc:
        log_event(
            logger,
            logging.WARNING,
            "provider_timeout",
            request_id=request_id,
            provider_id=payload.provider_id or "auto",
        )
        raise HTTPException(status_code=504, detail="Provider request timed out") from exc
    except Exception as exc:
        log_event(
            logger,
            logging.ERROR,
            "provider_failure",
            request_id=request_id,
            provider_id=payload.provider_id or "auto",
            error_type=type(exc).__name__,
        )
        raise HTTPException(status_code=502, detail="Provider operation failed") from exc


@app.post("/v1/fetch", response_model=FetchResponse, tags=["sources"])
async def fetch_sources(payload: FetchRequest, http_request: Request) -> FetchResponse:
    request_id = http_request.state.request_id
    for url in payload.urls:
        host = (url.host or "").lower().rstrip(".")
        if not host:
            raise HTTPException(status_code=400, detail="A valid hostname is required")
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test")):
            raise HTTPException(status_code=400, detail="Local and internal hosts are not allowed")
        await _validate_public_destination(
            host, url.port or (443 if url.scheme == "https" else 80)
        )

    provider_id = "unselected"
    started = time.perf_counter()
    try:
        provider = registry.select(operation=ProviderOperation.FETCH)
        provider_id = provider.metadata.provider_id
        if not circuit_breakers.allow_request(provider_id):
            raise CircuitOpenError(f"Provider '{provider_id}' circuit breaker is open")
        ledger.reserve(provider.metadata, settings, request_id=request_id)
        fetch_method = getattr(provider, "fetch", None)
        if fetch_method is None:
            raise ProviderNotFound("Selected provider does not implement fetch")
        timeout = min(provider.metadata.timeout_seconds, settings.request_timeout_seconds)
        result = await asyncio.wait_for(fetch_method(payload), timeout=timeout)
        elapsed_ms = (time.perf_counter() - started) * 1000
        circuit_breakers.record_success(provider_id)
        metrics.record_provider_call(
            provider_id,
            latency_ms=max(result.latency_ms, elapsed_ms),
            cost_usd=provider.metadata.estimated_cost_usd,
        )
        return FetchResponse(
            provider_id=result.provider_id,
            pages=result.pages,
            errors=result.errors,
            retrieved_at=result.retrieved_at,
            latency_ms=result.latency_ms,
        )
    except (BudgetRejected, ProviderNotFound, CircuitOpenError):
        raise
    except TimeoutError as exc:
        circuit_breakers.record_failure(provider_id)
        metrics.record_provider_call(
            provider_id,
            latency_ms=(time.perf_counter() - started) * 1000,
            error=True,
            timeout=True,
        )
        log_event(logger, logging.WARNING, "provider_fetch_timeout", request_id=request_id)
        raise HTTPException(status_code=504, detail="Source fetch timed out") from exc
    except Exception as exc:
        circuit_breakers.record_failure(provider_id)
        metrics.record_provider_call(
            provider_id,
            latency_ms=(time.perf_counter() - started) * 1000,
            error=True,
        )
        log_event(
            logger,
            logging.ERROR,
            "provider_fetch_failure",
            request_id=request_id,
            error_type=type(exc).__name__,
        )
        raise HTTPException(status_code=502, detail="Source fetch failed") from exc


@app.get("/v1/usage/reservations", tags=["operations"])
async def usage_reservations(
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, object]:
    """Return recent durable reservations for operational audit."""
    return {"items": ledger.reservation_history(limit), "limit": limit}


@app.post(
    "/v1/opportunities/normalize",
    response_model=NormalizeResponse,
    tags=["signal-radar"],
)
async def normalize(request: NormalizeRequest) -> NormalizeResponse:
    return normalize_opportunities(request.items, request.freshness_days)


@app.post(
    "/v1/opportunities/analyze",
    response_model=OpportunityAnalysisResponse,
    tags=["signal-radar"],
)
async def analyze(request: NormalizeRequest) -> OpportunityAnalysisResponse:
    """Normalize, verify, route for review, and rank supplied opportunities."""
    return analyze_opportunities(
        request.items,
        request.freshness_days,
        trusted_source_domains=set(settings.trusted_source_domains) or None,
        trust_policy=trust_policy,
    )


@app.post(
    "/v1/opportunities/score-fit",
    response_model=FitScoreResponse,
    tags=["signal-radar"],
)
async def score_fit(payload: FitScoreRequest) -> FitScoreResponse:
    """Score opportunities against an explicitly supplied organization profile."""
    assessments = [
        score_opportunity_fit(item, payload.profile) for item in payload.items
    ]
    return FitScoreResponse(total=len(assessments), assessments=assessments)


@app.post(
    "/v1/command-center/ingest",
    response_model=CommandCenterIngestResponse,
    tags=["command-center"],
)
async def command_center_ingest(
    payload: CommandCenterIngestRequest,
) -> CommandCenterIngestResponse:
    """Ingest discovered or migrated opportunities without overwriting manual edits."""
    try:
        tz = resolve_timezone(payload.timezone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    evaluated_at = utc_now()
    analysis = analyze_opportunities(
        payload.items,
        payload.freshness_days,
        now=evaluated_at,
        trusted_source_domains=set(settings.trusted_source_domains) or None,
        trust_policy=trust_policy,
    )
    stored, preserved = opportunity_store.upsert_analyzed(
        analysis.items,
        analysis.verifications,
        analysis.ranking_explanations,
        source_origin=payload.source_origin,
        now=evaluated_at,
    )
    return CommandCenterIngestResponse(
        evaluated_at_utc=evaluated_at,
        evaluated_date_local=evaluated_at.astimezone(tz).date().isoformat(),
        timezone=payload.timezone,
        total_received=analysis.total_received,
        total_ingested=len(stored),
        preserved_overrides_count=preserved,
        items=stored,
    )


@app.get(
    "/v1/command-center/opportunities",
    response_model=CommandCenterListResponse,
    tags=["command-center"],
)
async def command_center_list(
    review_state: Annotated[ReviewState | None, Query()] = None,
    source_origin: Annotated[SourceOrigin | None, Query()] = None,
    only_review_required: bool = Query(default=False),
    timezone: str = Query(default="UTC", max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
) -> CommandCenterListResponse:
    """List dual-read opportunities using a timezone-aware current date."""
    try:
        tz = resolve_timezone(timezone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    evaluated_at = utc_now()
    items = opportunity_store.list_opportunities(
        review_state=review_state,
        source_origin=source_origin,
        only_review_required=only_review_required,
        limit=limit,
    )
    return CommandCenterListResponse(
        evaluated_at_utc=evaluated_at,
        evaluated_date_local=evaluated_at.astimezone(tz).date().isoformat(),
        timezone=timezone,
        total=len(items),
        items=items,
    )


@app.get(
    "/v1/command-center/digest",
    response_model=None,
    tags=["command-center"],
)
async def command_center_digest(
    timezone: str = Query(default="UTC", max_length=64),
    output_format: Annotated[str, Query(alias="format")] = "json",
) -> Response | dict[str, Any]:
    """Generate an actionable JSON or Markdown Signal Radar digest."""
    if output_format not in {"json", "markdown"}:
        raise HTTPException(status_code=400, detail="format must be 'json' or 'markdown'")
    try:
        records = opportunity_store.list_opportunities(limit=500)
        digest = build_signal_digest(records, timezone=timezone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if output_format == "markdown":
        return PlainTextResponse(render_digest_markdown(digest), media_type="text/markdown")
    return digest.model_dump(mode="json")


@app.get(
    "/v1/command-center/export",
    tags=["command-center"],
)
async def command_center_export(
    timezone: str = Query(default="UTC", max_length=64),
) -> dict[str, Any]:
    """Export dual-read snapshot for backup, migration verification, or rollback."""
    try:
        return opportunity_store.export_dual_read(timezone=timezone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/v1/command-center/opportunities/{opportunity_key:path}/review",
    response_model=StoredOpportunity,
    tags=["command-center"],
)
async def command_center_review(
    opportunity_key: str,
    action: ReviewActionRequest,
) -> StoredOpportunity:
    """Record human approval, rejection, or manual overrides with audit history."""
    try:
        return opportunity_store.record_review(opportunity_key, action)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Opportunity not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get(
    "/v1/command-center/opportunities/{opportunity_key:path}/reviews",
    response_model=list[ReviewAuditEntry],
    tags=["command-center"],
)
async def command_center_review_history(
    opportunity_key: str,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ReviewAuditEntry]:
    """Return newest human-review audit entries for an opportunity."""
    if opportunity_store.get(opportunity_key) is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return opportunity_store.review_history(opportunity_key, limit=limit)


@app.get("/v1/policy", tags=["operations"])
async def active_policy() -> dict[str, Any]:
    """Return read-only runtime spend, trust-allowlist, and circuit-breaker policy."""
    return {
        "environment": settings.environment,
        "allow_paid_providers": settings.allow_paid_providers,
        "max_daily_spend_usd": settings.max_daily_spend_usd,
        "request_timeout_seconds": settings.request_timeout_seconds,
        "trusted_source_domains": sorted(settings.trusted_source_domains),
        "official_domains": sorted(settings.official_domains),
        "verified_aggregator_domains": sorted(settings.verified_aggregator_domains),
        "community_domains": sorted(settings.community_domains),
        "min_confidence_without_review": settings.min_confidence_without_review,
        "circuit_breaker_failure_threshold": settings.circuit_breaker_failure_threshold,
        "circuit_breaker_recovery_seconds": settings.circuit_breaker_recovery_seconds,
    }


@app.get("/v1/metrics", tags=["operations"])
async def runtime_metrics() -> dict[str, Any]:
    """Return in-process provider latency/error metrics, route counts, and breaker state."""
    return {
        **metrics.snapshot(),
        "circuit_breakers": circuit_breakers.snapshot(),
    }


@app.get("/v1/usage", tags=["operations"])
async def usage() -> dict[str, Any]:
    return {
        **ledger.snapshot(),
        "daily_ceiling_usd": settings.max_daily_spend_usd,
        "paid_providers_allowed": str(settings.allow_paid_providers).lower(),
    }
