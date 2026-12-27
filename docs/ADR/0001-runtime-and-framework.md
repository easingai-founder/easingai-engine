# ADR-0001: Runtime and Web Framework

- **Status:** Accepted
- **Context:** EDIF needs a typed, async-capable API service with automatic OpenAPI contracts, low memory footprint, and straightforward deployment on OCI/Linux/Docker.
- **Options considered:** FastAPI (Python 3.11+), Flask, Node/TypeScript (Express/Hono).
- **Decision:** Use **Python 3.11+ with FastAPI, Pydantic v2, httpx, and Uvicorn**.
- **Trade-offs:** Excellent typing, validation, and async provider I/O with minimal dependencies; Python GIL limits CPU-heavy workloads (not a bottleneck for I/O-bound provider orchestration).
