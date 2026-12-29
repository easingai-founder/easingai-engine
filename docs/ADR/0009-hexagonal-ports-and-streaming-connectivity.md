# ADR-0009: Hexagonal Ports, Streaming-First APIs, MCP, and Webhooks

- **Status:** Accepted
- **Context:** EasingAI needs to support multiple interchangeable providers across LLMs (Claude, Gemini, OpenAI via LiteLLM/OpenRouter), data connectors (TinyFish, AIsa, Exa), databases (SQLite, Postgres/Supabase, DuckDB, ClickHouse, SQL Server), orchestrators (state machine, LangGraph, Google ADK, Claude/OpenAI SDKs), voice/STT (Web Speech, `faster-whisper`, Deepgram, Wispr Flow), observability (OpenTelemetry → Langfuse/Cloud Trace), event buses (in-process, GCP Pub/Sub), MCP, and webhooks — without locking into any vendor or violating the `$0` default spend guardrail.
- **Options considered:**
  1. Directly install and wire every vendor SDK into product handlers.
  2. Pick a single hardwired stack (e.g., Postgres + LangGraph + OpenAI only).
  3. Define pure `Protocol` ports in `src/easingai_core/` with a fail-closed generic `AdapterRegistry`, env-driven `PlatformContainer`, unified `StreamEvent` SSE/NDJSON contracts, MCP safety tiers, and HMAC-SHA256 webhooks.
- **Decision:** Adopt option 3.
  - Zero vendor SDK imports inside `src/easingai_core/` or product domain modules.
  - Default every port to a zero-cost local adapter; reject unapproved paid adapters fail-closed.
  - Standardize streaming on `StreamEvent` (`schema_version="1.0"`) over SSE/NDJSON with `Last-Event-ID` support and keepalive comments.
  - Expose MCP tools with explicit safety tiers (`read_only`, `analyze`, `mutating`, `hitl_gated`).
  - Sign/verify webhooks with HMAC-SHA256 and a ±300s timestamp window; enqueue inbound webhooks asynchronously (`202 Accepted`).
  - Pass `ActorContext` (including `tenant_id`) into every port from day one.
- **Trade-offs:** Slightly more upfront interface boilerplate; eliminates vendor lock-in, prevents accidental billing, keeps CI fast, and enables parallel implementation of adapters, products, UI, and Terraform/GCP infra.
