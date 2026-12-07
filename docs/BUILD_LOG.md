# Build log: RevenuePilot

The original phase-by-phase notes, kept as a record of how and why each part was built. For the current overview, see the [README](../README.md).

---


**Your AI Growth Manager for Revenue.**

An AI Merchant Growth Agent that analyzes merchant data, finds revenue
opportunities, explains its reasoning, gets merchant approval where
required, safely executes actions through Razorpay test-mode APIs, and
maintains a full audit trail.

> **Status: Phases 1–14 complete** — PostgreSQL schema, migrations,
> deterministic seed data, a merchant-scoped REST API layer, a
> deterministic analytics/growth-signal engine, a ranked Opportunity
> Detection Engine, an AI Revenue Recovery Agent (an OpenAI-backed,
> tool-calling conversational agent focused on failed-payment
> recovery), a deterministic Policy Engine with real guardrail
> enforcement, an Execution Engine (preview → policy check → execute →
> audit) that can create a REAL Razorpay Test Mode Payment Link for a
> payment-recovery action, a signature-verified Razorpay webhook that
> ingests real payment events, a live-computed Revenue Recovery
> Dashboard (Potential/Recovered Revenue, Recovery Rate — never
> hard-coded), and a full React frontend wired to all of the above
> through real HTTP calls — no mocked data anywhere. Real user
> authentication and any *live* (non-Test-Mode) Razorpay payments are
> intentionally still out of scope (see "Known limitations").

## Architecture (summary)

```
Merchant Browser
   → React/Vite Frontend (Vercel)
   → FastAPI Backend (Render/Railway)
   → Agent Orchestrator (OpenAI, tool-calling only)
   → Policy Engine (deterministic, DB-backed)
   → Razorpay Test Mode APIs
   → PostgreSQL (source of truth for state + audit)
```

The LLM never touches money directly. Every financial action passes
through deterministic backend validation and a policy engine before
anything reaches Razorpay. See the full architecture writeup in the
project planning thread / `docs/` (added as later phases land).

## Repository layout

```
backend/     FastAPI app (Python)
frontend/    React + TypeScript + Vite app
docs/        Architecture, ERD, API docs (added in later phases)
```

## Local setup — backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # fill in values locally; never commit .env
```

You need a running PostgreSQL instance. Either run PostgreSQL yourself
and create the database/role referenced in `.env`, or use the provided
`docker-compose.yml`:

```bash
docker compose up -d db
```

Then run migrations and seed the demo dataset:

```bash
alembic upgrade head
python -m app.seed.seed_database
```

Start the API (port must match `FRONTEND_URL` in `.env` and
`VITE_API_BASE_URL` in `frontend/.env` — see `frontend/.env.example`):
```bash
uvicorn app.main:app --reload --port 8000
```

Verify it's running:
```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/health/db   # reports migration version + merchant count once seeded
```

Run tests:
```bash
python -m pytest tests/ -v
```
Tests are split into two groups:
- Plain unit/integration tests (no database needed) — always run.
- `@pytest.mark.db` tests, which run against `TEST_DATABASE_URL` (a
  separate database from your dev data — see `.env.example`). If
  PostgreSQL isn't reachable, these are **skipped** with an explicit
  message, never silently marked as passed. This group includes
  `tests/api/`, which spins up a second "Merchant B" directly in the
  test database (see `tests/api/conftest.py`) to prove — with a real
  second tenant, not a mock — that Merchant A can never read Merchant
  B's data through any endpoint, including via `?merchant_id=` query
  injection or direct-by-id requests.

## API layer (Phase 3)

Once the backend is running with a migrated + seeded database, the full
REST API is live at `http://localhost:8000/api/...` with interactive
docs at `http://localhost:8000/docs`.

**Demo identity — read this before using the API.** There is no real
login yet. Every request is automatically treated as the same fixed
seeded demo merchant via `app/core/demo_auth.py`, which is heavily
commented as **NOT production authentication**. No query parameter,
header, or body field can change which merchant a request acts as —
merchant identity always comes from that one backend dependency, never
from client input. This is what makes multi-tenant isolation
meaningful even before real auth exists: every endpoint filters by the
merchant id that dependency returns, and nothing else.

Endpoint groups (all read-only in this phase — no endpoint creates,
executes, or enforces anything yet):
- `GET /api/dashboard` — revenue/orders/customers summary, computed
  directly from real data (no AI-attributed or estimated figures yet)
- `GET /api/customers`, `/api/customers/{id}`, `/api/customers/{id}/orders`
- `GET /api/products`, `/api/products/{id}`, `/api/products/{id}/performance`, `/api/products/{id}/related`
- `GET /api/orders`, `/api/orders/{id}` (includes line items + latest payment status)
- `GET /api/payments`, `/api/payments/{id}`
- `GET /api/opportunities`, `/api/opportunities/{id}` (empty until the detection engine, a later phase, exists)
- `GET /api/campaigns`, `/api/campaigns/{id}`, `/api/campaigns/{id}/targets`
- `GET /api/offers`, `/api/offers/{id}`
- `GET /api/policies`, `/api/policies/{id}` (read-only; enforcement is a later phase)
- `GET /api/audit-logs`, `/api/audit-logs/{id}` — no mutating route exists for this resource at all
- `GET /api/agent/sessions`, `/api/agent/actions`, `/api/agent/tool-calls` (+ `/{id}` for each) — observability only, empty until the agent (a later phase) exists

List endpoints share one pagination shape:
```json
{"items": [...], "meta": {"page": 1, "page_size": 20, "total_items": 5200, "total_pages": 260}}
```
`page` defaults to 1, `page_size` defaults to 20 with a hard maximum of
100 (requests above that are rejected with a structured 422, not
silently clamped).



```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Visit `http://localhost:58204` (an intentionally uncommon dev port —
see `vite.config.ts` — to avoid colliding with other local services;
`.env.example` documents the matching `VITE_API_BASE_URL`). Every page
calls the real backend above; there is no mocked data or placeholder
UI anywhere in the app.

> **`VITE_API_BASE_URL` must match the port the backend is actually
> running on.** Vite only reads `frontend/.env` when its dev server
> starts, so editing it (or running the backend on a different port
> than the documented `8000`) after
> `npm run dev` is already running has no effect until you restart the
> dev server — every request will silently target the stale/default
> URL, fail before reaching the backend at all (nothing will appear in
> the backend's terminal), and the UI will show a generic error. If
> that happens, check the browser console: `apiClient` logs the exact
> `API_BASE_URL` it resolved to on every page load, and now throws a
> `Could not reach the API at <url>` error naming the URL it tried
> instead of a generic message.

Production build:
```bash
npm run build
```
Type-check without emitting (used in CI and before every commit):
```bash
npx tsc --noEmit -p tsconfig.app.json
```

## Analytics engine (Phase 4)

Deterministic, SQL-aggregation-based analytics computed on demand from
real order/customer/product data — no LLM involved, nothing hardcoded.
Same demo-identity model as the rest of the API (see above).

- `GET /api/analytics/overview` — revenue, customer, and abandoned-cart
  summary for a period
- `GET /api/analytics/revenue` — revenue summary + growth vs. the
  previous period + a time series (`granularity=day|week|month`)
- `GET /api/analytics/customers` — new/repeat/active/inactive counts,
  purchase frequency, average LTV, high-value and at-risk candidate counts
- `GET /api/analytics/products` — top by revenue/units, lowest performers,
  revenue contribution %, average selling price, cross-sell pairs, trend
- `GET /api/analytics/opportunities` — deterministic **growth signals**
  computed on the fly (see below) — these are analytics output, not the
  AI agent, and are never persisted to the `opportunities` table
- `GET /api/analytics/trends` — revenue/orders/new-customers time series

All accept `?period=7d|30d|90d|custom` (custom requires `start_date`
and `end_date`, both inclusive UTC dates). Growth-rate and percentage
figures are `null` — never `0`, `NaN`, or `Infinity` — when there's no
valid baseline to compare against (e.g. zero revenue in the prior period).

**Growth signal types**, generated only when real supporting data
exists: `abandoned_cart_recovery`, `customer_reactivation`,
`declining_product`, `strong_product`, `cross_sell_opportunity`,
`upsell_opportunity`, `revenue_growth`/`revenue_decline`. Each signal's
`estimated_revenue_impact` is clearly documented in its `description`
as either an observed figure (e.g. an actual revenue decline) or a
modeled estimate (e.g. cross-sell upside) — never presented as a
guaranteed outcome.

## Opportunity Detection Engine (Phase 5)

Converts Phase 4's growth signals into ranked, persisted, deduplicated
`Opportunity` rows — the input Phase 6's Merchant Growth Agent will
consume. No LLM, no fabricated numbers.

- `GET /api/opportunities` — list, filterable by `type`, `status`,
  `priority`, sortable by `sort_by=priority|impact|confidence`
- `GET /api/opportunities/{id}` — detail
- `GET /api/opportunities/summary` — counts by priority/type/status,
  total estimated revenue impact, top 5 opportunities

**When detection runs:** there's no background scheduler yet, so each
of the three endpoints above runs the detection engine synchronously
first (cheap — same indexed aggregate queries verified in Phase 4),
then reads the now-current table. This keeps opportunities fresh
without inventing a separate trigger endpoint.

**Opportunity types:** `abandoned_cart`, `reactivation`, `cross_sell`,
`upsell`, `declining_product`, `strong_product`, `revenue_growth`,
`revenue_decline` (the last four required a migration adding new
`opportunity_type` enum values).

**Scoring formula** (`app/modules/opportunities/scoring.py`):
```
priority_score = 0.5 × revenue_impact_score + 0.3 × confidence_score + 0.2 × urgency_score
```
where `revenue_impact_score` scales an opportunity's estimated impact
against the period's total revenue (20% share → 100), `confidence_score`
is the signal's confidence × 100, and `urgency_score` is a fixed,
documented per-type base rate. The 0–100 result buckets into
LOW/MEDIUM/HIGH/CRITICAL at fixed thresholds (30/55/75). Fully
deterministic — identical inputs always produce identical scores.

**Deduplication:** at most one *open* (non-terminal-status) opportunity
per `(merchant_id, type)`, enforced by a partial unique index at the
database level. Re-running detection updates the existing open
opportunity of that type in place rather than creating a duplicate —
verified by running detection twice and confirming identical row IDs.

**Observed vs. modeled:** every opportunity's `estimated_cost` is
honestly `0` and `estimated_roi` is honestly `null` — there's no real
cost data yet, so neither is fabricated. Cross-sell/upsell impact
figures are explicitly labeled as modeled estimates in their
`reasoning` text, never presented as measured outcomes.

## Merchant Growth Agent (Phase 6)

A conversational, tool-calling agent that answers merchant questions
("what should I focus on this week?", "why did revenue decline?",
"explain opportunity X") using **real data only** — it never invents
numbers, customers, products, or results.

- `POST /api/agent/chat` — send `{"message": "...", "session_id": null}`.
  Omit `session_id` to start a new conversation; pass one back to
  continue it. Response: `{session_id, message, tool_calls, llm_available, iterations_used}`.
- `GET /api/agent/sessions/{session_id}/messages` — paginated
  conversation history for a session.
- Existing Phase 3 observability endpoints (`/api/agent/sessions`,
  `/api/agent/actions`, `/api/agent/tool-calls`, + `/{id}`) now show
  real data once the agent has been used.

**LLM provider:** OpenAI, via the Chat Completions API with tool
calling (`app/modules/agent/llm.py`). Configured through the existing
`AI_API_KEY` / `AI_MODEL` environment variables (see `.env.example`) —
no key committed anywhere. The provider sits behind a small
`LLMProvider` interface so it can be swapped later without touching
the orchestration loop. *Note:* uses Chat Completions rather than the
newer Responses API because the pinned SDK version (`openai==1.58.1`)
doesn't expose `client.responses`; Chat Completions with tools remains
fully current and supported.

**How a chat request works:**
```
user message → LLM → tool call(s)? → validated, merchant-scoped tool
execution → tool result → LLM → ... → final answer
```
Bounded to 6 tool-call iterations (`MAX_TOOL_ITERATIONS`); if exceeded,
the agent returns a graceful "couldn't finish in the allowed steps"
message rather than looping. LLM timeouts, rate limits, and an
unconfigured/unreachable provider all return a graceful `200` with
`llm_available: false` — never a `500`.

**Tools (14, all read-only)** — `get_dashboard_summary`,
`get_revenue_analytics`, `get_customer_analytics`, `get_product_analytics`,
`get_opportunities`, `get_opportunity_detail`, `get_customer_details`,
`get_customer_orders`, `get_product_details`, `get_product_performance`,
`get_related_products`, `get_abandoned_cart_summary`, `get_growth_signals`,
`get_revenue_trends`. Each thinly wraps an existing service function —
no new business logic, no arbitrary SQL/code/shell access, and **no
tool's parameter schema includes `merchant_id`** (see below).

**Security — this is the part that matters most:**
- Merchant identity comes *only* from the existing `get_current_merchant`
  demo-auth dependency, exactly as in every other router. The LLM has
  no parameter through which to request another merchant's ID — it
  isn't in any tool's schema, and `execute_tool` explicitly drops a
  `merchant_id` key even if one somehow appears in LLM-supplied
  arguments. Verified by test: a "malicious" tool call carrying a
  forged `merchant_id` is simply ignored, and results are always
  scoped to the real caller.
- A client-supplied `session_id` is always checked against the
  authenticated merchant before use — another merchant's session
  (or a nonexistent one) returns `404`, never adopts or leaks it.
- Tool arguments are validated and allowlist-filtered per tool before
  execution; unknown tools, missing required arguments, and malformed
  UUIDs are all caught and turned into a safe error the agent can
  react to, never an unhandled exception.
- The system prompt explicitly instructs the agent to never reveal
  itself, never claim to execute actions, never fabricate figures, and
  to distinguish observed facts from modeled estimates — but the real
  enforcement is structural (see above), not just prompt-based.

**Conversation memory:** persisted via a new `agent_messages` table
(one row per user/assistant turn), scoped through `agent_sessions.merchant_id`
exactly like the existing `agent_actions`/`agent_tool_calls` tables.
Every tool call is logged to `agent_tool_calls` (tool name, arguments,
result, status, latency) for observability — no secrets are ever
logged (arguments/results only ever contain the same fields the REST
API itself would return, which already exclude password hashes,
payment credentials, etc.).

**Testing without live OpenAI access:** all deterministic tests
(`tests/agent/`, `tests/api/test_agent_chat_api.py`) use a scripted
fake `LLMProvider` via dependency override — no network access
needed. `tests/agent/test_live_llm_integration.py` is a real,
separate, always-honest live-integration test that only runs when
`AI_API_KEY` is set *and* `api.openai.com` is reachable; it correctly
skips (never fakes a pass) in this development sandbox, where
outbound network access is restricted to a fixed allow-list.

## Policy Engine (Phase 7)

A deterministic, DB-backed guardrail engine. Every guardrail lives on
the `policies` table (one row per merchant) and is evaluated by
`app/modules/policies/engine.py` — no LLM, no randomness, no network
call. The same rule implementation is used by both the standalone
what-if endpoint below *and* the Phase 8 execution engine, so there is
exactly one place a guardrail could ever be wrong, never two copies
that drift apart.

- `POST /api/policies/simulate` — evaluates a hypothetical action
  (`action_type`, optional `customer_id`/`product_id`, discount %/
  amount, estimated cost, projected margin %) against this merchant's
  REAL current policy and REAL action history, and returns
  `ALLOW` / `DENY` / `REQUIRES_REVIEW` plus every guardrail reason
  that applied (never short-circuited on the first violation) — a pure
  what-if that never creates or executes anything.
- `GET /api/policies` — now also returns the Phase 7 guardrail fields
  (`max_discount_amount`, `min_margin_percent`, `daily_budget`,
  `monthly_budget`, `allowed_segments`, `cooldown_hours`,
  `max_outreach_attempts`) alongside the original Phase 2 fields.

**Guardrails enforced** (see `app/models/policy.py` for the exact
field-to-rule mapping): maximum discount % and discount amount,
minimum post-discount margin %, maximum per-transaction amount, daily
and monthly spend budgets (aggregated from real `EXECUTED` actions,
never fabricated), customer-segment allow-listing, a per-customer
cooldown window, a per-customer/action-type outreach-attempt cap, and
an action-type allow/block exception list layered independently on
top of every numeric rule (the seeded demo policy blocks
`win_back_outreach` outright, as a live example).

**Batched context loading** (`app/modules/policies/context.py`): a
fixed, small number of aggregate SQL queries per merchant loads
today's spend, this month's spend, and per-customer/action-type last-
action-time + attempt-count — so evaluating one action or a whole
batch of proposed actions costs the same number of round-trips.

**Verified with real HTTP requests against a real PostgreSQL database**
(`tests/api/test_policy_engine_api.py`, 34 tests) — every decision
(`ALLOW`/`DENY`/`REQUIRES_REVIEW`), every guardrail individually and in
combination, exact boundary values (e.g. a discount exactly at the
limit is allowed, one cent over is denied), zero values, repeated
calls proven byte-for-byte deterministic, invalid payloads, a
merchant with no policy row, and merchant isolation (Merchant B's
customers/products/spend can never affect Merchant A's evaluation).

## Execution Engine (Phase 8)

Turns an evaluated action into a persisted, auditable record — and
only ever executes it if the policy engine, checked again immediately
before execution, agrees.

- `POST /api/execution/preview` — evaluates a proposed action via the
  same Policy Engine as above and persists the result as an `Action`
  row (`ALLOW` → `previewed`, `DENY` → `denied`, `REQUIRES_REVIEW` →
  `requires_review`). Supports an optional `idempotency_key`: retrying
  with the same key returns the original row rather than creating a
  duplicate. Rejects `mode: "live"` today with a clear error — there
  is no real payment/outreach provider integrated yet, so "live"
  execution would otherwise be a placeholder that pretends to do
  something it can't; `simulate` is the only mode that actually runs.
- `POST /api/execution/execute` — executes a previously-previewed
  action by id. A `denied` action can never execute (`409`). A
  `requires_review` action needs `approved_by` (`400` without it). The
  policy is **re-evaluated from scratch** (current policy row, current
  action history) immediately before execution — a decision made at
  preview time is never trusted blindly, since budgets/cooldowns/
  outreach counts are time-dependent and can legitimately change
  between preview and execute. An already-`executed` action returns
  unchanged on retry (idempotent — safe for duplicate requests). A
  genuine execution-time failure (e.g. the linked product's inventory
  hit zero after preview) is not an HTTP error — it's recorded on the
  action as `status: "failed"` with `failure_reason` set, and returned
  as `200`, exactly like a real integration would report a failure.
- `GET /api/execution/actions`, `GET /api/execution/actions/{id}` —
  the full ledger of every action ever previewed/executed, filterable
  by status/type/customer, merchant-scoped like everything else.

**Audit logging:** every preview, execution, and policy-recheck denial
writes an `audit_logs` row (`action_previewed`, `action_executed`,
`execution_denied_on_recheck`, `action_execution_failed`) via
`app/modules/audit/service.py::record_audit_log` — the audit trail
stays read-only over HTTP (no mutating route exists) while still being
genuinely populated by real backend events, not just a description of
what a route *would* log.

**Verified with real HTTP requests against a real PostgreSQL database**
(`tests/api/test_execution_engine_api.py`, 29 tests) — successful
execution, a `DENY`'d action correctly refusing to execute, a
`REQUIRES_REVIEW` action refusing to execute without approval and then
executing once approved, the mandatory pre-execution policy recheck
catching both a newly-tightened budget and a newly-added approval
requirement, idempotency and duplicate requests on both preview
(`idempotency_key`) and execute (retrying an executed action), a real
execution-time failure (zero inventory), rejection of unsupported
`live` mode, audit log entries for every step, and merchant isolation
(Merchant B's actions/spend never leak into or affect Merchant A's).

## Razorpay Test Mode integration (Phase 11)

The foundation for turning a detected revenue-leakage opportunity into
a real Razorpay Test Mode payment recovery: a webhook endpoint that
safely ingests Razorpay payment events, and an adapter Phase 13 uses
to actually create a recovery Payment Link.

- `POST /api/webhooks/razorpay` — receives Razorpay webhook
  deliveries. Every event is HMAC-SHA256 signature-verified against
  `RAZORPAY_WEBHOOK_SECRET` *before* anything else happens; an
  invalid or missing signature is rejected (`400`) without touching
  the database at all. Supports `payment.failed`, `payment.authorized`,
  `payment.captured`, and `order.paid` — the four events this
  project's single revenue-recovery use case needs (other event types
  are safely acknowledged and recorded, never a `500`, but don't
  trigger any side effect).
- **Idempotent by construction, not by convention:** a DB-level unique
  constraint on `(provider, provider_event_id)` (`app/models/payment_event.py`)
  means a duplicate webhook delivery — which Razorpay's own docs say
  can happen — is a guaranteed no-op, even under a concurrent race
  (caught via `IntegrityError`, not just an app-level check-then-insert).
  The event id comes from Razorpay's `X-Razorpay-Event-Id` header when
  present, or a deterministic hash of the event body otherwise, so
  the exact same redelivered payload dedupes correctly either way.
- **Merchant scoping is never client-supplied.** A webhook payload
  carries no RevenuePilot merchant id, and none is ever read from
  it. The merchant is resolved *only* by matching the event back to a
  `Payment` row RevenuePilot already owns: first by RevenuePilot's own
  `reference_id` (embedded in `notes` when a Payment Link is created —
  see Phase 13 below), then by Razorpay's payment id, then by
  Razorpay's order id. If nothing matches, the event is still recorded
  (for audit/debugging) with `merchant_id = NULL` and is never
  attributed to any merchant.
- **Adapter** (`app/modules/razorpay/adapter.py`): calls Razorpay's
  REST API directly via `httpx` (already a project dependency), with
  HTTP Basic Auth (`RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET`), rather
  than the `razorpay` PyPI SDK referenced in an earlier phase's
  `requirements.txt`. That SDK imports `pkg_resources` (part of
  `setuptools`) at import time, which is no longer bundled by default
  in Python 3.12 virtualenvs — it cannot actually be imported in this
  environment without adding `setuptools` as a brand-new dependency
  solely to unblock two thin operations `httpx` already covers
  (HMAC verification is five lines of stdlib; Payment Link creation is
  one POST request). The unused, broken SDK reference was removed from
  `requirements.txt` accordingly.
- **Verified with 30 tests, no live Razorpay account or network
  required anywhere** (`tests/api/test_razorpay_webhook_api.py` — 18
  real-HTTP tests against a real PostgreSQL database; `tests/unit/test_razorpay_adapter.py`
  and `test_razorpay_events.py` — 30 pure unit tests for the adapter's
  HTTP error handling and the payload normalizer): valid
  `payment.captured`/`payment.failed`/`order.paid` webhooks correctly
  updating the matching `Payment` row's status, correct amount/currency
  mapping, invalid/missing/unconfigured-secret signatures all rejected
  before any DB write, malformed JSON and structurally-invalid payloads
  rejected, exact-duplicate redelivery (with and without an event-id
  header) never double-processed, an unsupported event type safely
  acknowledged with zero side effects, merchant scoping via both
  `reference_id` and raw Razorpay ids, an unmatched event correctly
  left with `merchant_id = NULL`, a spoofed `merchant_id` inside the
  payload proven to have zero effect, and the adapter's own timeout/
  auth/invalid-request/server-error/malformed-response handling.

**New table:** `payment_events` (Alembic migration `070d049a900b`,
verified upgrade→downgrade→upgrade with zero drift) — the append-only
webhook ledger described above.

## AI Revenue Recovery Agent (Phase 12)

The existing Merchant Growth Agent (Phase 6) is extended, not
replaced, with four new read-only tools focused on one thing: finding
and proposing recovery of failed-payment revenue leakage.

- **`get_failed_payments`** — the raw pool of this merchant's FAILED
  payments, most recent first, with customer context.
- **`get_payment_history`** — one customer's payment attempts across
  *every* status, so the agent can see patterns a single order can't
  (e.g. "failed twice before succeeding").
- **`get_recovery_opportunities`** — the SAME deterministic ranking
  (`app/modules/payments/recovery.py`: 60% value + 40% recency,
  documented formula, not a black box) the Phase 14 dashboard uses —
  the agent never invents its own scoring.
- **`propose_recovery_action`** — validates a hypothetical
  `PAYMENT_RECOVERY` action against the merchant's REAL, current
  Policy Engine (the exact same `evaluate()` the execution engine
  calls) and returns the real decision (`allow`/`deny`/
  `requires_review`) with real reasons. **Never** persists an `Action`
  row, **never** calls Razorpay, **never** modifies the `Payment` —
  this is a preview only, proven by a dedicated test
  (`test_propose_recovery_action_never_persists_an_action_row`).

**The AI proposes; it cannot execute.** There is no tool in the
registry that creates, approves, or executes anything (verified by
`test_no_recovery_tool_can_create_approve_or_execute_anything`, which
scans every registered tool name for execution-shaped verbs). Turning
a proposal into a real Payment Link always requires a separate,
explicit `POST /api/execution/preview` → (approval, if required) →
`POST /api/execution/execute` call through the Actions page — never
automatically because the agent suggested it.

- **System prompt** (`app/modules/agent/prompts.py`) rewritten around
  revenue recovery: what "revenue leakage" means here, the
  observed-fact vs. calculated-metric vs. estimated-figure vs.
  recommendation distinction, an explicit ban on claiming any action
  "happened," and a standing instruction to always call
  `propose_recovery_action` before suggesting a specific recovery
  (never assert an action would be approved without checking).
- **Fallback preserved:** if `AI_API_KEY`/OpenAI is unavailable, the
  existing Phase 6 fallback behavior is unchanged — RevenuePilot still
  serves deterministic recovery opportunities via
  `GET /api/execution` tooling and the Opportunities/Actions pages,
  with an honest "LLM unavailable" badge in the chat UI, never a
  fabricated answer.
- **Verified with 22 new tests, no live OpenAI required**
  (`tests/agent/test_revenue_recovery_tools.py`): real ranked
  candidates, real policy DENY (25% discount vs. a 10% policy max),
  real REQUIRES_REVIEW (this merchant's policy requires approval for
  everything), determinism (same input → byte-identical output twice),
  merchant-id-in-arguments ignored, invalid/missing/not-found
  payment/customer ids handled gracefully, and the structural
  no-execution-tool guarantee above. The existing generic agent-loop
  tests (`tests/agent/test_service_loop.py`) already cover max-
  iterations enforcement, LLM timeout/rate-limit/unavailable handling,
  and the unconfigured-LLM fallback path — all shared machinery the
  new tools run through unchanged.

**New enum value:** `PolicyActionType.PAYMENT_RECOVERY` (Alembic
migration `3081d8231245`, verified upgrade→downgrade→upgrade), so the
Policy Engine and Execution Engine can evaluate this action type
exactly like every other one.

## Real Razorpay Test Mode recovery execution (Phase 13)

Phase 11 built the webhook/adapter foundation; Phase 12 gave the agent
something to propose. Phase 13 connects the two into ONE real,
end-to-end action: **creating a real Razorpay Test Mode Payment Link
for a specific failed payment**, through the existing Phase 8
execution engine — no new execution architecture, no new state
machine, no new approval flow.

**What changed, precisely:**
- `ExecutionMode.LIVE` is real for exactly one `action_type`,
  `payment_recovery` — every other action type still only supports
  `SIMULATE` (there's still no real outreach/discount-application
  provider, and this project deliberately implements one real action
  well rather than many shallow ones). Requesting `mode: "live"` for
  any other `action_type` is rejected with a clear `400`, at both
  preview and execute time.
- `POST /api/execution/preview` gained a `payment_id` field —
  **required** for `action_type=payment_recovery`, **rejected** for
  every other action type (a Pydantic model validator enforces this,
  never silently ignored). The referenced payment must belong to the
  current merchant and be in `status=failed`, or preview returns `400`
  — exactly like the `customer_id`/`product_id`/`opportunity_id`
  ownership checks already in place.
- `POST /api/execution/execute`, for a `LIVE` `payment_recovery`
  action, re-validates from scratch immediately before calling
  Razorpay: re-fetches the linked `Payment` row and confirms it is
  *still* `status=failed` (it may have been recovered by a real
  webhook, or a different action, since preview) — a "stale preview"
  is a recorded `FAILED` outcome with a clear reason, never a
  duplicate Payment Link. This runs *in addition to*, not instead of,
  the existing Phase 8 policy re-evaluation.
- The exact charge amount (`payment.amount` minus any discount) is
  computed by ONE shared function
  (`app.modules.payments.recovery.compute_recovery_charge_amount`),
  used identically by the AI's preview estimate
  (`propose_recovery_action`) and the real Razorpay call — they can
  never silently drift apart.
- **Idempotency:** an already-`EXECUTED` action is always returned
  unchanged on a repeat `/execute` call — Razorpay is never called a
  second time for the same action, verified with 3 back-to-back
  `/execute` calls (including a third with a *different* approver)
  against a real fake-adapter call counter that stays at exactly `1`.
  A duplicate `/preview` with the same `idempotency_key` likewise
  reuses the same `Action` row rather than creating a second one
  (existing Phase 8 mechanism, unchanged). **Known limitation:** if
  the HTTP request to Razorpay itself times out or the process crashes
  *after* Razorpay creates the link but *before* the response is
  processed, that action is marked `FAILED` and a retry (via a new
  preview) could create a second real Payment Link — Razorpay's
  Payment Links API has no request-level idempotency key to prevent
  this at the provider side. Documented here rather than silently
  assumed away.
- **Errors are safe and specific, never an HTTP error:** missing
  credentials, rejected credentials, invalid requests, timeouts, and
  generic provider errors are each caught separately and turned into a
  clear, secret-free `Action.failure_reason` with `status=failed` and
  an HTTP `200` (a provider failure is a real, recorded business
  outcome — exactly like the existing zero-inventory failure path from
  Phase 8 — never a `5xx`).
- **New `Action` columns** (Alembic migration
  `bb3509c3c201`, verified upgrade→downgrade→upgrade with zero drift):
  `payment_id` (which payment this action targets), and
  `provider_reference_id` / `provider_payment_link_url` /
  `provider_status`, populated only after a successful LIVE
  `payment_recovery` execution — never for `SIMULATE`, and never a
  secret (Razorpay's own Payment Link id and public short URL only).
- **Creating a Payment Link is explicitly NOT "recovered revenue."**
  The linked `Payment` row's `status` is left exactly as-is (`failed`)
  by the execution engine — it only ever changes to `authorized`/
  `captured` via a real, signature-verified Razorpay webhook (Phase
  11), confirmed by a dedicated test
  (`test_live_execution_success_creates_payment_link`). This is the
  backbone of the Phase 14 dashboard's "Potential vs. Recovered"
  distinction.

**Verified with 18 new tests, mocked Razorpay adapter, real HTTP,
real PostgreSQL** (`tests/api/test_razorpay_execution_api.py`):
successful LIVE execution end-to-end (preview → approve → execute →
Payment Link fields populated), policy denial (excessive discount)
blocking execution before Razorpay is ever called, the
requires-approval gate, triple-duplicate `/execute` calls with exactly
one real provider call, all four categorized provider failure modes
(not configured / auth rejected / timeout / generic error) each
producing a distinct, secret-free failure reason, a stale preview
(payment recovered elsewhere before execute) never creating a
duplicate link, merchant-mismatched/invalid/non-failed `payment_id`
all rejected at preview, `payment_id` required-for and rejected-for
the right action types, `mode=live` rejected for non-recovery action
types, and a policy tightened *after* preview correctly denying
execution on the mandatory recheck.

**Manual Razorpay Test Mode verification (not run in this
environment — no outbound network access here; see "Known
limitations"):**
1. Create a free Razorpay account and switch the dashboard to **Test
   Mode** (top-left toggle).
2. Settings → API Keys → generate a **Test** key pair; set
   `RAZORPAY_KEY_ID`/`RAZORPAY_KEY_SECRET` in `backend/.env`.
3. Settings → Webhooks → add `https://<your-public-backend-url>/api/webhooks/razorpay`,
   subscribe to `payment.failed`, `payment.authorized`,
   `payment.captured`, `order.paid`; copy the generated secret into
   `RAZORPAY_WEBHOOK_SECRET`.
4. In the app: open a failed payment's recovery action, approve it if
   required, and execute it — `provider_payment_link_url` in the
   response (and the Actions page) is a real, clickable Razorpay Test
   Mode Payment Link.
5. Open that link and pay using [Razorpay's published Test Mode card
   numbers](https://razorpay.com/docs/payments/payments/test-card-details/)
   (never real card details in Test Mode).
6. Razorpay delivers a real `payment.captured`/`order.paid` webhook to
   step 3's URL; RevenuePilot's webhook handler (Phase 11) marks the
   matching `Payment` as `captured` and records an audit log entry —
   only at this point does the dashboard count it as recovered
   revenue.

## Revenue Recovery Dashboard (Phase 14)

Makes the AI-revenue-recovery business impact visible without
hard-coding a single number — every figure below is a live SQL
aggregate over real `Payment`/`Action` rows, computed on every
request (`app/modules/dashboard/recovery.py`).

**`GET /api/dashboard/recovery`** returns, with the exact formula
documented in that module's docstring:
- `failed_payment_value` / `recoverable_payments` — the current,
  still-unrecovered leakage pool (`SUM`/`COUNT` of `status=failed`
  payments).
- `recovered_revenue` — **the project's one hard rule**: counts a
  payment only if it is currently `authorized`/`captured` **and** has
  a real `EXECUTED` `payment_recovery` `Action` pointing at it. An AI
  estimate, a preview, or a `SIMULATE`-mode action never counts here —
  only a real Razorpay Test Mode Payment Link that a real,
  signature-verified webhook has since confirmed paid.
- `potential_revenue` (`failed_payment_value + recovered_revenue`) and
  `recovery_rate` (`recovered_revenue / potential_revenue`, `null`
  rather than a division-by-zero when there's nothing to recover yet).
- `recovery_actions_total/_successful/_failed` and
  `recovery_action_success_rate` — outcome counts for
  `payment_recovery` actions specifically (a "successful" execution
  means a real Payment Link was created, not that the customer has
  paid yet — that's what `recovered_revenue` tracks separately).

**`GET /api/payments/recovery-opportunities`** exposes the exact same
deterministic, value+recency ranking of failed payments the Phase 12
AI agent's `get_recovery_opportunities` tool uses
(`app/modules/payments/recovery.py`) — available over plain REST so
the Dashboard and Payments pages work identically whether or not
`AI_API_KEY` is configured (the Phase 12 "AI unavailable" fallback
requirement, extended to the dashboard).

**Frontend:**
- **Dashboard** gained an "AI Revenue Recovery" section above the
  existing store metrics — Potential Revenue, Recovered Revenue,
  Recovery Rate, Recoverable Payments — plus a Razorpay Test Mode
  badge and an explicit disclaimer that potential/estimated figures
  are ranking heuristics, not guarantees.
- **Payments** gained a "Recovery Opportunities" table (ranked failed
  payments, customer context, recovery score) with a "Create Recovery
  Action" button that opens the real Phase 13 LIVE execution flow for
  that exact payment, plus Razorpay reference columns on the main
  payments table.
- **Actions** gained an `action_type` filter, a per-row "Razorpay Test
  Mode" badge + provider status for `payment_recovery` actions, and a
  detail-panel section showing the provider reference and a clickable
  recovery Payment Link when one exists. A successfully executed
  `payment_recovery` action displays as **"recovered"** in the status
  badge — a purely presentational label (`src/lib/format.ts`'s
  `actionDisplayStatus`); the backend's `ActionExecutionStatus` state
  machine is unchanged, so there is no second, duplicate state system.
- **AI Growth Agent** suggested prompts now lead with recovery use
  cases ("Find my biggest revenue leakage today.", "Recover revenue
  from failed payments.", …).

Verified live against the real backend in this environment (not just
unit-tested): a full preview → policy `requires_review` → approve →
re-check → execute cycle against a real seeded failed payment,
confirming the graceful, secret-free failure path when no Razorpay
Test Mode credentials are configured (`RAZORPAY_KEY_ID`/`_SECRET`
unset here), and the resulting `action_execution_failed` audit log
entry.

## Frontend (Phase 9)

The full React app now calls the real backend above for every page —
no mocked data, no static placeholders. Built on the existing Phase 1
design system (Tailwind v4 CSS-first theming, the `Button`/`Card` kit),
extended with `Table`, `Badge`, `Select`, `Input`, `Modal`, `Pagination`,
`Spinner`/loading states, `EmptyState`/`ErrorState`, and small
dependency-free SVG line/bar charts (`src/components/ui/`).

**Pages, all wired to real endpoints:**
- **Dashboard** — `GET /api/dashboard` plus the Phase 14 "AI Revenue
  Recovery" section (`GET /api/dashboard/recovery`).
- **Analytics** — `GET /api/analytics/{overview,revenue,products,opportunities}`
  with a period selector (7d/30d/90d) and a real revenue trend chart.
- **Opportunities** — list/detail/summary from Phase 5, with a
  "Preview Action" flow into the Phase 8 execution engine.
- **Customers**, **Products**, **Orders**, **Campaigns**, **Offers** —
  paginated lists with real filters/search, detail modals (order
  history, product performance/related products, line items, campaign
  targets).
- **AI Growth Agent** — a real chat UI against `POST /api/agent/chat`,
  session continuation, and tool-call badges; an honest "LLM
  unavailable" fallback badge when no `AI_API_KEY` is configured,
  never a fabricated answer; suggested prompts focused on revenue
  recovery (Phase 14).
- **Actions** — the Phase 8 action ledger, with an in-app "New Action
  Preview" flow (preview → approve → execute), a full policy-
  snapshot/decision-reasons detail view, an `action_type` filter, and
  Razorpay Test Mode / provider-reference detail for `payment_recovery`
  actions (Phase 13/14).
- **Payments** — the payment ledger plus a Phase 14 "Recovery
  Opportunities" table (ranked failed payments) with a one-click
  "Create Recovery Action" flow into the real Phase 13 LIVE execution
  path for that exact payment.
- **Audit Log** — the real, read-only `audit_logs` table.
- **Policies** — the real guardrail values from `GET /api/policies`,
  plus an in-app "Simulate a Policy Decision" form against
  `POST /api/policies/simulate`.

Every list page has real loading, empty, and error states (with retry)
— see `src/hooks/useAsync.ts` and `src/components/ui/States.tsx` —
and every page is usable down to a narrow mobile viewport (the sidebar
collapses; content reflows to a single column).

`npx tsc --noEmit` and `npm run build` both pass with zero errors.

## Environment variables

See `backend/.env.example` and `frontend/.env.example`. Never commit a
real `.env` file. Secrets (`AI_API_KEY`, `RAZORPAY_KEY_ID`,
`RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `JWT_SECRET`) must be
added to your deployment platform's environment variable settings, not
pasted into chat or committed to Git.

## Demo credentials

After seeding, a demo merchant ("Aarambh Lifestyle") and user exist:
- Email: `demo@revenuepilot.ai`
- Password: `RevenuePilotDemo!2026`

(Auth endpoints/login flow are not implemented until a later phase —
this credential is stored, hashed, in the seeded `users` table for
when they are.)

## What's implemented so far

**Phase 1 — scaffolding:**
- FastAPI app with structured JSON logging, structured error envelope,
  CORS locked to the frontend origin, and `/api/health` + `/api/health/db`.
- React + TypeScript + Vite app with Tailwind CSS v4 (CSS-first theming
  via `@theme`, no legacy `tailwind.config.js`), React Router route
  table for all ten planned pages, a sidebar `AppShell` layout, a small
  reusable UI kit (`Button`, `Card`), an `apiClient` fetch wrapper
  matching the backend's error envelope, and an `AuthContext`
  placeholder (in-memory only — real login arrives with backend auth).

**Phase 2 — database foundation:**
- SQLAlchemy 2.x models for all 17 tables (merchants, users, customers,
  products, product_relations, orders, order_items, payments,
  campaigns, campaign_targets, offers, policies, agent_sessions,
  agent_actions, agent_tool_calls, audit_logs, opportunities) — UUID
  primary keys, `NUMERIC`/`Decimal` for every monetary value (never
  float), native Postgres enums, and DB-level `CHECK` constraints that
  enforce monetary reconciliation (an order's total must always equal
  its components; a line item's total must always equal quantity ×
  unit price) — not just application-level validation.
- Alembic migrations, verified `upgrade head` → `downgrade base` →
  `upgrade head` on a clean database with zero model/migration drift.
- A deterministic seed script (`app/seed/seed_database.py`) generating
  ~5,200 customers, ~520 products, ~14,000 orders (with realistic
  abandoned-cart, at-risk/high-LTV, and cross-sell/upsell patterns
  built in on purpose, for later opportunity-detection phases to find)
  — fixed random seed, reset-and-reseed idempotent (proven via
  identical MD5 checksums across repeated runs).
- `/api/health/db` reports real migration version, schema readiness,
  and merchant count — never a connection string or credential.

**Phase 3 — read-only REST API layer:**
- 30 merchant-scoped GET endpoints across 11 domains (dashboard,
  customers, products, orders, payments, opportunities, campaigns,
  offers, policies, audit logs, agent observability) — see the API
  layer section above.
- Every endpoint is scoped by merchant id sourced exclusively from the
  `get_current_merchant` demo-auth dependency, never from client input;
  agent tables (which have no `merchant_id` column of their own) are
  scoped by joining through `agent_sessions`.
- Consistent Pydantic request/response schemas (never raw SQLAlchemy
  objects returned), a shared pagination envelope with a hard max page
  size of 100, and structured 4xx errors for invalid input.
- Audit logs are read-only by construction — no POST/PUT/PATCH/DELETE
  route exists for that resource at all.
- Verified with a real second "Merchant B" (its own customer, product,
  order, payment, campaign, offer, policy, opportunity, agent session/
  action/tool-call, and audit log row) proving isolation by actual
  test, not assumption — including query-parameter injection attempts
  (`?merchant_id=<other>`) and direct-by-id access attempts, all of
  which correctly 404 or return unaffected results.

**Phase 4 — analytics & growth-signal engine:**
- 6 merchant-scoped analytics endpoints (see the analytics section
  above), all SQL-aggregation-based — verified via `EXPLAIN ANALYZE`
  to use existing indexes (e.g. `ix_orders_merchant_status_created`)
  rather than scanning full tables into Python.
- Deterministic period resolution (`7d`/`30d`/`90d`/custom range),
  timezone-safe (UTC throughout), with matching previous-period windows
  for growth comparisons.
- Seven growth-signal types computed live from real data — never
  persisted, never LLM-generated, and never fabricated when the
  underlying data doesn't support them (e.g. no reactivation signal
  without at least one qualifying high-value inactive customer).
- All edge cases handled explicitly: zero orders/customers/revenue,
  no previous-period baseline, division by zero — all return `null`,
  `0`, or an empty list as appropriate, never `NaN`/`Infinity`.

**Phase 5 — opportunity detection engine:**
- 3 endpoints (list/detail/summary) turning Phase 4's growth signals
  into persisted, ranked `Opportunity` rows — see the section above.
- Extended the `opportunity_type` enum (4 new values) and added
  `priority`/`priority_score`/`supporting_metrics`/`evidence` columns
  plus a partial unique index for deduplication, via a proper Alembic
  migration verified upgrade → downgrade → upgrade with zero drift.
- Deterministic scoring formula, documented and unit-tested at its
  boundaries (never divides by zero, never exceeds 100, higher
  confidence/impact always scores higher).
- Verified deduplication empirically: running detection repeatedly
  against unchanged data produces byte-identical opportunity IDs, never
  duplicates, enforced at the DB level.

**Phase 6 — Merchant Growth Agent:**
- Conversational, tool-calling agent (OpenAI Chat Completions) backed
  by 14 read-only tools that thinly wrap existing services — see the
  section above for the full list, security model, and architecture.
- New `agent_messages` table (one migration, verified zero drift and a
  clean upgrade→downgrade→upgrade cycle) persists conversation turns,
  scoped exactly like existing agent tables.
- Bounded tool-call loop (max 6 iterations), graceful handling of LLM
  unavailability/timeout/rate-limit — every failure mode returns a
  clean `200` with an honest message, never a `500`.
- Verified merchant isolation specifically against the agent surface:
  cross-merchant session continuation 404s, a forged `merchant_id` in
  tool arguments is silently ignored, and a tool call "asked" (by a
  scripted adversarial test) to fetch another merchant's customer
  correctly finds nothing.

**Phase 7 — Policy Engine:** deterministic guardrail evaluation
(`app/modules/policies/engine.py` + `context.py` + `exceptions.py`),
new guardrail columns and the `actions` ledger table (Alembic
migration, upgrade→downgrade→upgrade verified with zero drift),
`POST /api/policies/simulate`, and 34 real-HTTP tests covering every
guardrail, decision, boundary, and isolation case — see the Policy
Engine section above.

**Phase 8 — Execution Engine:** `app/modules/execution/service.py` +
`router.py` + `schemas.py` implementing preview → policy check →
execute → audit, a mandatory pre-execution policy recheck, idempotency
on both preview and execute, a real (non-fabricated) execution-time
failure path, and 29 real-HTTP tests — see the Execution Engine
section above. One additional migration (`margin_percent` on
`actions`) was added specifically so the pre-execution recheck can
re-evaluate the exact same margin figure seen at preview time.

**Phase 9 — Frontend:** every page listed in the Frontend section
above now calls the real backend; `tsc --noEmit` and `npm run build`
both pass with zero errors.

**Phase 11 — Razorpay integration foundation:** `POST /api/webhooks/razorpay`,
the `RazorpayAdapter`, event normalization, and the `payment_events`
ledger — see the Razorpay Test Mode integration section above.

**Phase 12 — AI Revenue Recovery Agent:** four new read-only agent
tools (`get_failed_payments`, `get_payment_history`,
`get_recovery_opportunities`, `propose_recovery_action`), a
recovery-ranking module, and a rewritten system prompt — see the AI
Revenue Recovery Agent section above.

**Phase 13 — real Razorpay Test Mode execution:** `ExecutionMode.LIVE`
is real for `action_type=payment_recovery`, creating an actual
Razorpay Test Mode Payment Link through the existing Phase 8 execution
engine — see the "Real Razorpay Test Mode recovery execution" section
above.

**Phase 14 — Revenue Recovery Dashboard:** `GET /api/dashboard/recovery`
and `GET /api/payments/recovery-opportunities`, computing every figure
live from real `Payment`/`Action` rows (never hard-coded), plus the
matching Dashboard/Payments/Actions/Agent frontend updates — see the
"Revenue Recovery Dashboard" section above.

**Not yet implemented:** real user authentication/login, and live
(non-Test-Mode) Razorpay payments — this project intentionally only
ever integrates Razorpay Test Mode, never real money. `ExecutionMode.LIVE`
itself IS implemented, but only for `action_type=payment_recovery`
(see Phase 13 above); every other action type still only supports
`SIMULATE`, since no real outreach/discount-application provider is
integrated for them.

## Known limitations

- No real authentication yet — every API request is treated as the
  same fixed demo merchant (see the API layer section above). This is
  intentional and clearly isolated in code, not an oversight.
- The Merchant Growth Agent (Phase 6) has not been verified against a
  live OpenAI connection in this development environment (no outbound
  network access to `api.openai.com` here) — only the deterministic
  tool-calling/orchestration logic has been verified, using a scripted
  fake LLM provider. It should work against real OpenAI given a valid
  `AI_API_KEY` and network access; run `tests/agent/test_live_llm_integration.py`
  in an environment with both to confirm. The frontend's Agent page
  handles this honestly — an unconfigured/unreachable LLM shows a
  visible "LLM unavailable" badge rather than a fabricated answer.
- No live outreach provider is integrated for any non-recovery action
  type — `mode: "live"` is rejected with a clear error for those,
  rather than pretending to call anything; only
  `action_type=payment_recovery` supports real `mode: "live"`
  execution (a real Razorpay Test Mode Payment Link — see Phase 13
  above), and only in Test Mode, never real money.
- The real Razorpay Test Mode Payment Link flow (Phase 13) has been
  verified with a mocked adapter in the automated test suite, and its
  graceful "credentials not configured" failure path has been
  confirmed live (via real HTTP end-to-end: preview → requires-review
  → approve → execute → `failure_reason` + `action_execution_failed`
  audit log entry, no secrets in the response), but the actual
  Razorpay API call itself has NOT been exercised against a live
  Razorpay Test Mode account in this development environment (no
  outbound network access here) — see "Manual Razorpay Test Mode
  verification" above for the exact manual steps to confirm it
  end-to-end with real Test Mode credentials.
- The Policy Engine's minimum-margin guardrail only fires when a
  caller explicitly supplies a projected `margin_percent` — there is
  no real per-unit cost ledger to derive it from automatically, so
  omitting it skips the check rather than fabricating a value from
  `Product.margin_band` (a qualitative band, not a real cost figure).

## License

MIT — see `LICENSE`.
