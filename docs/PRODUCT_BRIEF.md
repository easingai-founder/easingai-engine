# EDIF Product Brief & Scope

## Purpose
The **EasingAI Data Intelligence Framework (EDIF)** is the provider-agnostic data,
evidence, cost-control, and orchestration backend hosted in `easingai-engine`.
**Signal Radar** is EDIF's first consumer: it discovers, normalizes, verifies,
routes for human review, and ranks startup programmes, grants, cloud/AI credits,
and hackathons.

## Non-goals (MVP)
- Replacing or rebuilding the existing Lovable **Launchpad Prime** or
  **Opportunity Command Center** UI.
- Exposing vendor API keys to frontend clients.
- Allowing silent fallback from free-tier endpoints to billable API calls.
- Fabricating sample opportunities, deadlines, eligibility criteria, or credit balances.
- Operating multi-tenant public SaaS auth before user/role identity is designed.

## Platform Ownership Boundaries
| Component | Repository / Host | Responsibility |
| :--- | :--- | :--- |
| **EasingAI Platform** | `easingai-founder/easingai` | Product applications, dashboards, user-facing workflows, enterprise planning |
| **easingai-engine** | `easingai-founder/easingai-engine` | Backend intelligence, execution runtime, observability, security |
| **EDIF** | `easingai-engine` (`src/edif/`) | Provider registry, spend guards, evidence contracts, durable ledgers |
| **Signal Radar** | `easingai-engine` (`src/edif/signal_radar.py`, `trust_policy.py`, `evidence_verification.py`) | Opportunity discovery, claim verification, trust tiers, review routing, ranking |
| **Opportunity Command Center** | Existing Lovable project | Human-in-the-loop review UI integrated via authenticated EDIF APIs |

## Open Questions
1. **Lovable Opportunity Command Center schema:** Exact `localStorage` key names
   and TypeScript record shape are still needed to build the live migration mapper.
2. **AIsa verification:** Requires an authenticated read-only session to confirm
   current credits, MCP tool catalogue, and pricing before any integration.
3. **TinyFish live quota:** Requires server-side `TINYFISH_API_KEY` provisioned in
   deployment secrets to verify Hobby free Search/Fetch behavior end-to-end.
4. **Multi-host deployment:** Requires PostgreSQL/Redis selection once traffic
   moves beyond single-host SQLite.
