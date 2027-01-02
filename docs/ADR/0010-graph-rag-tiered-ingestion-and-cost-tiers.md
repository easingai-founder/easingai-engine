# ADR-0010: Knowledge Graph, Hybrid GraphRAG, Tiered Ingestion, and Free-vs-Priced Provider Shifting

- **Status:** Accepted
- **Context:** Single-case JSON correlation links cannot answer multi-hop cross-case campaign queries (e.g., shared phishing domain → IP → transcript → brand). Single-shot JSON ingestion wastes CPU/RAM/dollars on large audio/video and duplicates. Finally, moving between `$0` free/local development, bounded free-first hybrid pilots, and priced cloud providers must never require code rewrites or risk silent billing.
- **Decision:**
  1. **Knowledge Graph & Hybrid GraphRAG (7 new ports in `src/easingai_core/ports.py`):**
     - `GraphStorePort` with bi-temporal edges (`observed_at`, `valid_from`, `valid_to`) and evidence lineage.
     - 4-way Hybrid retrieval combining lexical BM25 (exact IOCs/hashes), dense vector (`EmbeddingPort` + `VectorIndexPort`), 1–3 hop graph traversal, and fusion/reranking (`RerankerPort`, RRF default).
     - `DocumentParserPort` for structure-aware hierarchical chunking (`ParsedChunk`), `AgentMemoryPort` for persistent episodic/entity memory, and `ThreatIntelExportPort` for STIX 2.1 / TAXII 2.1 / C2PA hooks.
  2. **Graph DB targets:** Default local `$0` to embedded `sqlite-graph` / `networkx` (or `Kuzu`). Production target supports **Neo4j** (Cypher 25 + native vector/fulltext) *or* **PostgreSQL + Apache AGE + `pgvector`** (single-database option) behind the same `GraphStorePort`.
  3. **Tiered, Outbox-Backed Ingestion (`IngestPipelinePort`):**
     - Direct-to-object-storage presigned uploads (`PresignedUploadRequest`/`Response`) keep large media out of FastAPI RAM.
     - Exact SHA-256 + near-duplicate perceptual hashing (`pHash`/`SimHash`/`MinHash`) before expensive parsing.
     - Transactional `OutboxEvent` relay into `EventBusPort` + canonical entity resolution before micro-batched `UNWIND` / Arrow / Parquet writes.
     - Progressive execution: `tier_1_cpu_fast` (`$0` CPU) → `tier_2_local_enrich` (only on uncertainty) → `tier_3_async_heavy` (GPU/LLM gated by confidence and budget).
  4. **Explicit Free ↔ Hybrid ↔ Priced Provider Shifting (`PricingTier`, `SwitchingMode`, `SelectionDecision`):**
     - Every adapter declares `pricing_tier` (`free`, `self_hosted`, `freemium`, `paid`) and optional `CostProfile`.
     - One env var (`EASINGAI_PROVIDER_PROFILE=free|hybrid|priced`) switches platform policy globally; per-capability `EASINGAI_*_ADAPTER` overrides remain available.
     - `strict_free` (default) blocks all billable adapters even when requested by ID.
     - `free_first_with_cap` prefers self-hosted/free/freemium and only shifts to paid when no non-paid adapter is available **and** `EASINGAI_ALLOW_PAID_ADAPTERS=true` **and** cost fits both `EASINGAI_MAX_CALL_COST_USD` and remaining `EASINGAI_MAX_DAILY_SPEND_USD`.
     - `priced_preferred` selects priced providers when explicitly allowed and within caps, otherwise transparently downgrades to free/self-hosted.
     - Every resolution returns an auditable `SelectionDecision` recording `reason`, `switched_from`, and `budget_capped`.
- **Trade-offs:** Adds 7 small `Protocol` definitions and explicit cost-policy fields; preserves fast pure-Python CI, eliminates silent billing, unlocks multi-hop GraphRAG and high-throughput media ingestion, and keeps every vendor replaceable.
