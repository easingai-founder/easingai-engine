# EasingAI Vendor & Zero-Cost Tool Scorecard

> Last reviewed: 2026-12-11  
> Owner: EasingAI engineering  
> Policy: $0 default. No paid API calls, credit top-ups, auto-reloads, or new subscriptions without explicit approval. Verify current account quota and pricing before enabling any provider in production.

This scorecard distinguishes **connector availability** from **account authentication**, **quota verification**, and **permission to spend**. A tool appearing in a connector catalogue does not prove that its vendor account is connected.

## Status definitions

- **Verified**: a live account, endpoint, or operation was checked during the review.
- **Available / unverified**: a connector or product is present, but account auth, plan, or quota has not been checked.
- **Not connected / not verified**: no current usable connection was confirmed.
- **Free tier**: vendor-published free allowance; it is not a guarantee that this account has access or remaining quota.

## Recommended stack

| Priority | Provider | EDIF role | Current status | Cost guard / fallback |
|---|---|---|---|---|
| P0 | GitHub | Source of truth, issues, roadmap, PRs, CI | Connected; repository write operations previously verified | GitHub Free for public/private repos and core collaboration; monitor Actions minutes/storage. |
| P0 | Cloudflare | DNS, Pages, Workers, edge routing | `easingai.site` zone active; cloudflared service previously active | Workers Free published allowance: 100,000 requests/day; Pages Free published allowance: 500 builds/month. Keep within free limits; fallback to static hosting or local development. |
| P0 | TinyFish TinySearch / TinyFetch | Signal discovery and page extraction | TinyFish connector connected; wallet last checked at $9.816 on 2026-12-11 16:54 UTC | Vendor lists TinySearch and TinyFetch free allowances. Prefer free endpoints; do not invoke paid TinyAgent, TinyBrowser, or TinyResearch without approval. Wallet balance is not spending authorization. |
| P1 | Gemini API | Optional classification, summarization, relevance reasoning | Account quota not verified | Use only a confirmed free-tier model/quota and non-sensitive data. Free-tier data-use terms require privacy review. Hard-disable paid fallback. |
| P1 | Exa | Search / research provider and fallback | Exa tools available; account plan and quota unverified | Check dashboard quota and billing before calls. Keep provider behind budget guard; TinyFish Search is fallback. |
| P1 | n8n Community Edition | Internal scheduling and workflow orchestration | Local `/healthz` returned HTTP 200; Docker status not independently verified in latest check | Self-host for internal workflows under Sustainable Use License. Do not package as a customer-facing hosted workflow service without checking licensing. |
| P2 | Vercel | Optional preview/frontend deployment | Team authorization believed completed by user; project listing still needs a successful verification | Verify team/project access and plan. Hobby is restricted to personal, non-commercial use; prefer Cloudflare for commercial EasingAI deployment unless an appropriate Vercel plan is confirmed. |

## Optional / deferred providers

| Provider | Potential role | Current status | Decision |
|---|---|---|---|
| Lovable | Rapid UI prototyping for existing Launchpad and Opportunity Command Center | Workspace Pro plan and projects previously inspected; build credits previously exhausted | Preserve existing projects; do not depend on new builds until credits are confirmed. |
| Supabase | Auth / database / storage | Lovable integration catalogue lists it; live account connection not confirmed | Not an EDIF MVP dependency. Initial design avoids a database. |
| Neon | Managed PostgreSQL | Not connected; free plan published | Consider only if persistence becomes necessary; do not provision now. |
| Oracle Cloud (OCI) | Compute / storage | Prior Always Free/trial situation needs direct console verification | Verify tenancy, resources, and trial expiry in OCI console before relying on it. Back up any trial resources before expiry. |
| Apify | Specialized scraping actors | Lovable connector catalogue lists it; account and billing not verified | Defer; use TinyFish free discovery/extraction first. |
| Zoho Books / CRM / Mail | Business operations and notifications | Books/CRM listed in Lovable connector catalogue; account-level connector auth not confirmed here | Not part of EDIF core. Add only for a concrete workflow. |
| ElevenLabs / Runway / Higgsfield | Voice, image, and video experiences | Tool integrations/catalogue entries exist; vendor plan and quota not checked | Non-core; exclude from MVP and block paid generation by default. |
| AIsa | Agent / model routing | Not connected to the current tool environment; prior $21 balance was observed on 2026-12-04 but is stale | Reconnect and recheck balance, current pricing, and auth before use. Never infer remaining credit from the historical balance. |

## Published pricing and policy references

Check these official pages again before implementation because vendor limits and terms can change.

- GitHub Free: https://github.com/pricing
- GitHub Actions billing: https://docs.github.com/en/billing/managing-billing-for-your-products/about-billing-for-github-actions
- Cloudflare Workers pricing: https://developers.cloudflare.com/workers/platform/pricing/
- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- TinyFish: https://tinyfish.ai/ and https://docs.tinyfish.ai/
- Gemini API pricing: https://ai.google.dev/gemini-api/docs/pricing
- Gemini API terms / data use: https://ai.google.dev/gemini-api/terms
- Exa: https://exa.ai/pricing
- n8n Sustainable Use License: https://docs.n8n.io/sustainable-use-license/
- Vercel pricing: https://vercel.com/pricing
- Vercel Hobby fair-use / commercial restrictions: https://vercel.com/docs/limits/fair-use-guidelines
- Lovable pricing: https://lovable.dev/pricing
- Supabase pricing: https://supabase.com/pricing
- Neon pricing: https://neon.com/pricing
- Oracle Cloud Free Tier: https://www.oracle.com/cloud/free/
- Apify pricing: https://apify.com/pricing
- AIsa: https://aisa.one/

## Mandatory provider guardrails

1. No provider may silently fall back from free to paid.
2. Keep a per-provider request counter, daily/monthly budget, timeout, retry ceiling, and circuit breaker.
3. Treat unknown quota, unknown billing status, and unknown terms as **disabled** until verified.
4. Never send secrets, credentials, personal financial data, or confidential customer data to free-tier AI endpoints without an explicit privacy/security review.
5. Store API keys only in secret managers or deployment environment variables; never commit keys to Git or place them in prompts/issues.
6. Cache and deduplicate discovery requests; preserve source URL, retrieval timestamp, and evidence snippet for every Signal Radar finding.
7. Record provider, model/endpoint, request count, estimated cost, and outcome for each call.
8. Use a deterministic fallback order and stop rather than incur a charge when all approved free options are exhausted.

## Verification backlog

- [ ] Vercel: confirm team authorization, list team projects, inspect linked Git repository and deployment status.
- [ ] TinyFish: provision API key into server-side environment (never chat/source), explicitly enable Search, and verify the live integration. Recheck free Search/Fetch quotas before production.
- [ ] Gemini: verify AI Studio account, selected model free-tier eligibility, quota, and data-use terms.
- [ ] Exa: verify account authentication, plan, usage, and billing safeguards.
- [ ] n8n: verify container/service version, backup freshness, and Docker health with appropriate host permissions.
- [ ] OCI: inspect tenancy and resource status directly in OCI Console; confirm any trial-resource deadlines.
- [ ] AIsa: reconnect through a supported integration and verify current credit balance and pricing before use.
- [ ] Review this scorecard monthly and after any vendor pricing or terms change.

## EDIF MVP recommendation

Start with GitHub + Cloudflare + TinyFish Search/Fetch. Add Gemini and Exa only after quota and billing checks. Use the existing self-hosted n8n instance for internal scheduling if its service and backup health are confirmed. Keep the MVP stateless and avoid provisioning a database until an explicit persistence requirement appears.
