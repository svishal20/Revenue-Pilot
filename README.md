# RevenuePilot

**An AI growth manager for online merchants: it finds lost revenue, proposes a fix, and only acts when guardrails and a human approve.**

Built for the Razorpay AI Buildathon (Track 01: AI Growth and Agentic Commerce). It runs entirely on Razorpay **Test Mode**, so no real money moves.

![RevenuePilot dashboard](docs/dashboard.png)

## Demo

[Watch the demo video]((https://github.com/user-attachments/assets/480d8b65-6e56-4039-8c11-c89a5603f597) (about 3 minutes, with narration)

The demo walks through the dashboard, ranked failed payments, the policy engine's approval decision, and the action record.

## The problem

Merchants lose revenue every day to failed payments and missed opportunities. Fixing them is slow, manual work: find the payment, decide what to do, contact the customer, and check the result.

An AI that acts on its own inside a payments system is risky. A wrong discount or a message sent to the wrong customer costs real money and trust.

## The solution

RevenuePilot splits the work so the AI never touches money directly.

1. **The AI proposes.** An OpenAI tool-calling agent reads the merchant's data through read-only tools and recommends recovery actions.
2. **A policy engine decides.** Deterministic rules return `ALLOW`, `DENY` or `REQUIRES_REVIEW` with the reasons. No model is involved.
3. **A human approves** where the policy requires it.
4. **The execution engine acts.** It runs preview, then a policy re-check, then execute, then an audit entry. For a payment-recovery action it creates a Razorpay Test Mode Payment Link.
5. **A signed webhook closes the loop.** Razorpay payment events are verified with an HMAC signature, and recovered revenue is computed live on the dashboard.

```mermaid
flowchart LR
  A[Merchant browser<br/>React + TypeScript] --> B[FastAPI backend]
  B --> C[AI agent<br/>OpenAI, read-only tools]
  C --> D[Policy engine<br/>ALLOW / DENY / REQUIRES_REVIEW]
  D --> E[Human approval]
  E --> F[Execution engine<br/>preview, re-check, execute, audit]
  F --> G[Razorpay Test Mode<br/>Payment Links]
  G --> H[Signed webhook]
  H --> B
  B --> I[(PostgreSQL<br/>state + audit log)]
```

## Safety design

- **The agent cannot execute anything.** No tool in its registry creates, approves or executes an action. A test scans every registered tool name for execution-shaped verbs.
- **One rule implementation.** The what-if endpoint and the execution engine call the same `evaluate()` function, so the rules can never drift apart.
- **Guardrails enforced:** maximum discount and amount, minimum margin, daily and monthly budgets, segment allow-list, per-customer cooldown, outreach attempt cap, and an action-type block list. Every violated rule is reported, not just the first.
- **Merchant isolation.** Merchant identity comes from one backend dependency, never from client input. Tests create a second merchant and prove the first can't read its data, including through `?merchant_id=` injection.
- **Verified webhooks.** Incoming Razorpay events are accepted only with a valid signature.
- **Append-only audit log.** There is no route that edits or deletes audit entries.

## Tech stack

Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, OpenAI tool calling, Razorpay Test Mode (REST over `httpx`), React, TypeScript, Vite, pytest, Docker Compose.

## Run it locally

You need Python 3.11 or 3.12, Node.js 18 or newer, and PostgreSQL 16 (through Docker or a normal install).

### 1. Database

Using Docker, from the repository root:

```bash
docker compose up -d db
```

Without Docker, install PostgreSQL 16 and create the user and databases:

```sql
CREATE ROLE revenuepilot LOGIN PASSWORD 'revenuepilot_dev_pw';
CREATE DATABASE revenuepilot OWNER revenuepilot;
CREATE DATABASE revenuepilot_test OWNER revenuepilot;
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
```

Edit `backend/.env`:

| Variable | What it is |
|---|---|
| `JWT_SECRET` | Any long random text. |
| `AI_API_KEY` | Your OpenAI key. Optional: without it the app still runs and shows an "LLM unavailable" badge instead of inventing an answer. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | **Test Mode** keys from the Razorpay Dashboard. Never use Live keys. |
| `RAZORPAY_WEBHOOK_SECRET` | The secret for your registered webhook URL, `/api/webhooks/razorpay`. |

The database settings already match the setup above. Then run:

```bash
alembic upgrade head
python -m app.seed.seed_database
uvicorn app.main:app --reload --port 8000
```

Check it at `http://localhost:8000/api/health`. Interactive API docs are at `http://localhost:8000/docs`.

### 3. Frontend

In a new terminal:

```bash
cd frontend
npm install
cp .env.example .env            # Windows: copy .env.example .env
npm run dev
```

Open `http://localhost:58204`. The seeded demo merchant, Aarambh Lifestyle, is used for every request, so there is no login.

## Tests

```bash
cd backend
python -m pytest tests/ -v
```

There are about 400 tests. With a PostgreSQL database reachable at `TEST_DATABASE_URL`, 400 pass and 1 is skipped. Without a database, the database tests skip explicitly and never count as passed.

## Results

- The dashboard computes potential revenue, recovered revenue and recovery rate live from the database. Nothing is hard-coded.
- The seeded dataset is synthetic, so its numbers are not real merchant results.

## Known limitations

- **No real authentication.** Every request is treated as one seeded demo merchant. This is isolated in `app/core/demo_auth.py` and is not production auth.
- **Test Mode only.** Only the `payment_recovery` action can run live, and only against Razorpay Test Mode. Other action types reject `live` mode.
- **Live calls are not covered by automated tests.** The OpenAI agent and the Razorpay Payment Link call are tested with a scripted fake provider and a mocked adapter. To see them end to end, run the app with your own keys.
- **Minimum-margin rule is opt-in.** It only applies when a margin is supplied, because the data has no per-unit cost ledger.

## Built by

Srishti Sharma and Vishal Sharma, B.Tech students at JECRC Foundation, Jaipur.

## How it was built

Built with the help of AI coding tools (Claude Code and Cursor). Every behaviour described above is covered by automated tests. The phase-by-phase history is in [docs/BUILD_LOG.md](docs/BUILD_LOG.md).

## License

MIT. See `LICENSE`.
