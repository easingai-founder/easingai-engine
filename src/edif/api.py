"""FastAPI application for EDIF."""
from __future__ import annotations

import asyncio
import hmac
import ipaddress
import logging
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from edif.budget import BudgetRejected
from edif.sqlite_budget import SQLiteSpendLedger
from edif.evidence_verification import OpportunityAnalysisResponse
from edif.config import Settings
from edif.models import (
    FetchRequest,
    FetchResponse,
    NormalizeRequest,
    NormalizeResponse,
    ProviderMetadata,
    SearchRequest,
    SearchResponse,
    ProviderOperation,
)
from edif.providers.empty import EmptyDemoProvider
from edif.providers.tinyfish import TinyFishSearchProvider
from edif.registry import ProviderNotFound, ProviderRegistry
from edif.service import SearchService
from edif.signal_radar import analyze_opportunities, normalize_opportunities

settings = Settings.from_env()
logging.basicConfig(level=settings.log_level, format="%(message)s")
logger = logging.getLogger("edif")
registry = ProviderRegistry()
tinyfish_provider = TinyFishSearchProvider.from_env()
if tinyfish_provider is not None:
    registry.register(tinyfish_provider)
registry.register(EmptyDemoProvider())
ledger = SQLiteSpendLedger(os.getenv('EDIF_USAGE_DB_PATH', 'data/edif_usage.sqlite3'))
search_service = SearchService(registry, settings, ledger)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "edif_started environment=%s providers=%s",
        settings.environment,
        len(registry.list_metadata()),
    )
    yield
    logger.info("edif_stopped")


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
            return JSONResponse(
                status_code=401,
                content={"detail": "Valid bearer token required", "code": "unauthorized"},
                headers={"x-request-id": request_id},
            )

    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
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
    except (BudgetRejected, ProviderNotFound):
        raise
    except TimeoutError as exc:
        logger.warning("provider_timeout request_id=%s provider=%s", request_id, payload.provider_id or "auto")
        raise HTTPException(status_code=504, detail="Provider request timed out") from exc
    except Exception as exc:
        logger.exception("provider_failure request_id=%s provider=%s", request_id, payload.provider_id or "auto")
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
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise HTTPException(status_code=400, detail="Non-public IP addresses are not allowed")

    try:
        provider = registry.select(operation=ProviderOperation.FETCH)
        ledger.reserve(provider.metadata, settings, request_id=request_id)
        fetch_method = getattr(provider, "fetch", None)
        if fetch_method is None:
            raise ProviderNotFound("Selected provider does not implement fetch")
        timeout = min(provider.metadata.timeout_seconds, settings.request_timeout_seconds)
        result = await asyncio.wait_for(fetch_method(payload), timeout=timeout)
        return FetchResponse(
            provider_id=result.provider_id,
            pages=result.pages,
            errors=result.errors,
            retrieved_at=result.retrieved_at,
            latency_ms=result.latency_ms,
        )
    except (BudgetRejected, ProviderNotFound):
        raise
    except TimeoutError as exc:
        logger.warning("provider_fetch_timeout request_id=%s", request_id)
        raise HTTPException(status_code=504, detail="Source fetch timed out") from exc
    except Exception as exc:
        logger.exception("provider_fetch_failure request_id=%s", request_id)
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
    """Normalize, verify and rank supplied opportunities using existing evidence."""
    return analyze_opportunities(request.items, request.freshness_days)


@app.get("/v1/usage", tags=["operations"])
async def usage() -> dict[str, Any]:
    return {
        **ledger.snapshot(),
        "daily_ceiling_usd": settings.max_daily_spend_usd,
        "paid_providers_allowed": str(settings.allow_paid_providers).lower(),
    }
