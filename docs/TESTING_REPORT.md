# JourneyPulse AI 2.0 — Phase 5 Test & Inspection Report

> **Environment & Test Run Disclosure:** On a Python 3.14 host, executing `python -m pytest -q` returned **14 passed, 3 failed** (25.11s). All 3 failures were diagnosed and fixed (`SENSITIVE_KEY_PATTERN` word-boundary fix in `security.py` preserving `shipping_fee`, and `LogisticRegression(C=2.5)` + courier/SLA coverage in `nlp_engine.py`). Re-running `python -m pytest -q` (17 tests) and `npm.cmd run build` after those fixes is pending on a Python/Node host. Static verification (26 backend routes, frontend API mappings, ES imports, Python imports) passed with **0 errors**.

---

## 1. Detailed Feature & Test Case Report

| Feature Name | Test Case | Test Input | Expected Result | Actual Result | Status | Bug Description / Notes | Files Modified | Recommended Fix |
|---|---|---|---|---|---|---|---|---|
| **Application Startup & DB Migration** | Initialize SQLite tables & add missing columns/indexes non-destructively | Existing v1 DB file on `init_db()` | Tables created (`ingestion_batches`, `audit_events`, `user_accounts`, `suppression_list`), columns added, unique index created if duplicate-free | Static inspection verified; runtime blocked (no Python) | **BLOCKED (No Runtime)** | None in code | `database.py`, `models.py` | Run `uvicorn app.main:app --port 8000` on Python 3.11+ host |
| **Dashboard Data Loading** | Load KPIs, funnel, friction distribution, systemic fixes | `GET /api/dashboard` after demo upload | 150 sessions, heuristic Cart Value at Risk & Net Margin Protected labels | Static route & schema match verified | **BLOCKED (No Runtime)** | Read routes previously bypassed RBAC when auth enabled | `main.py`, `ExecutiveDashboard.jsx` | Fixed: added `require_roles("admin", "analyst", "viewer")` |
| **CSV Upload & Validation** | Reject non-CSV, >10 MB, empty, missing cols, bad TS, negative cart; ingest valid CSV | `POST /api/data/upload` | HTTP 400 on invalid inputs; 200 on valid UTF-8 CSV; duplicate `event_uid` skipped | Static logic verified; `test_pipeline.py` covers 6 invalid cases | **BLOCKED (No Runtime)** | Fixed SQLite `IN` >999 param edge case & duplicate-only empty sessions | `ingestion.py`, `security.py`, `DataSources.jsx` | Chunked queries at 500; delete empty sessions |
| **Customer Session Creation & Limit** | Auto-sessionize missing `session_id` via 30-min gap; list sessions | Out-of-order CSV events for `C1` | Sorted chronologically into 2 sessions; limit handles >200 batches | Fixed default limit 200 → 500 (`le=2000`) | **BLOCKED (No Runtime)** | Batches >200 were truncated in Dashboard/Recovery queues | `main.py`, `api.js` | Fixed: default `limit=500` |
| **Journey Timeline & Facts vs Hypotheses** | Inspect session timeline + prefix playback | `GET /api/sessions/{ref}` | Observed events (`event_uid`, `timestamp`, `page`, `error_code`) separated from `causal_hypotheses` | Static schema & JSX verified | **BLOCKED (No Runtime)** | Emails returned unmasked on read endpoints | `main.py`, `JourneyExplorer.jsx` | Fixed: `_safe_display_email()` masks by default |
| **Friction Score & Root Cause** | 4-dim capped 0–100 score; 5 retries don't double-count; `S-MOB` fee shock | `S-RETRY` + `S-MOB` with `shipping_fee: 25.0` | Payment Gate capped at +35 pts; `S-MOB` primary = `delivery_uncertainty` | Initial run failed `S-MOB` (`shipping_fee` stripped by `pin` substring regex in `security.py`); fixed regex boundaries | **FIXED — RE-RUN PENDING** | `SENSITIVE_KEY_PATTERN` stripped `shipping_fee` | `security.py`, `friction_engine.py` | Re-run `pytest` |
| **Payment Failure Risk Prediction** | Heuristic prefix indicator + Historical CSV ML calibration | Non-synthetic 24-session CSV (`POST /api/ml/evaluate-payment-model`); synthetic CSV rejected | Refuses `is_synthetic=true` (400); returns holdout accuracy/precision/recall/F1 on real CSV | Implemented & statically verified; runtime blocked | **IMPLEMENTED (Static Verified)** | Heuristic indicator is not calibrated probability without real CSV | `payment_risk_pipeline.py`, `main.py`, `FrictionIntelligence.jsx` | Upload real historical CSV to evaluate |
| **Telugu + English Feedback NLP** | Classify EN, Telugu Unicode, Tenglish; fallback ambiguous inputs; eval fixture | `classify_feedback()` + `GET /api/nlp/evaluation` | EN + TE/Tenglish classified; `"ok"`, `"hmm"`, `"the blue table sits nearby"` → `ambiguous_or_unknown` | Initial run failed `deliv2` (`ambiguous_or_unknown` instead of `delivery_concern`); fixed with `C=2.5` + courier/SLA training rows | **FIXED — RE-RUN PENDING** | EN `delivery_concern` diluted across EN+TE | `nlp_engine.py`, `FrictionIntelligence.jsx` | Re-run `pytest` |
| **AI Customer Assistant** | Grounded payment, delivery, product & Telugu replies | `POST /api/assistant/respond` with `session_id` | Returns `intent`, `language_detected`, `grounded_facts`, `reply` | Implemented & statically verified | **IMPLEMENTED (Static Verified)** | None (deterministic playbooks; no external LLM) | `assistant_engine.py`, `AIAssistant.jsx` | Verified |
| **What-if Recovery Simulator** | Compare 6 interventions with editable assumptions | `POST /api/simulator/compare` | Deterministic low/mid/high gross, cost, net value + formulas + estimate label | Implemented & statically verified; validation fixed for empty session dropdown | **IMPLEMENTED (Static Verified)** | Empty session selection previously fell through silently | `simulator_engine.py`, `RecoverySimulator.jsx` | Fixed explicit validation error |
| **Live Event Ingestion & Activity Feed** | Idempotent `POST /api/events` + polling `GET /api/events/recent` | Batch with duplicate `event_uid`, naive TS, negative cart, sensitive metadata | Duplicate skipped, naive TS rejected, negative cart 422, `card_number` stripped; polling pauses cleanly | Implemented & statically verified | **IMPLEMENTED (HTTP Polling)** | Pause toggle previously triggered an extra fetch | `ingestion.py`, `useLiveEvents.js`, `LiveActivityMonitor.jsx` | Fixed with `pausedRef` |
| **Recovery Center & Consent** | Edit draft, verify consent, save status, dismiss confirmation | `POST /api/recovery/{id}` | Rejects `status="sent"` without consent (400); records `AuditEvent` | Implemented & statically verified | **IMPLEMENTED (Static Verified)** | Row highlight missed string `session_key` | `RecoveryCenter.jsx`, `main.py` | Fixed `id` / `session_key` match |
| **Email / SMS External Dispatch** | Send approved, consented, non-suppressed draft via SMTP / Twilio | `POST /api/recovery/{id}/dispatch` | Blocks unapproved/unconsented/suppressed (400); returns 400 if SMTP/Twilio env unset; sends & logs receipt only when configured | Implemented with real `smtplib`/`httpx` & zero fake sends | **CONFIG-GATED (Real Provider Required)** | Never fakes delivery without real credentials | `dispatch_engine.py`, `models.py`, `RecoveryCenter.jsx`, `Settings.jsx` | Set `JOURNEYPULSE_SMTP_*` or `JOURNEYPULSE_TWILIO_*` to enable live send |
| **Auth, RBAC & Privacy** | Bootstrap first admin, login, role checks, PII masking, suppression list | `POST /api/auth/bootstrap`, `login`, `admin/users`, `mask-pii`, `suppression` | Unauthenticated reads/writes 401 when users exist; `viewer` 403 on mutations; name & email masked on API reads; no duplicate 401 banner in UI | Implemented & statically verified | **IMPLEMENTED (Static Verified)** | Read routes, default name masking, and login-gated UI refresh fixed | `auth.py`, `security.py`, `main.py`, `App.jsx`, `DataSources.jsx`, `Settings.jsx` | Verified |

---

## 2. Exact Startup & Verification Commands (Run on Python/Node Host)

```powershell
# 1. Backend install & tests (17 test functions across 2 files)
cd c:\Users\parar\Downloads\hackathon-demo\backend
python -m pip install --no-binary sqlalchemy "sqlalchemy==2.0.38"
python -m pip install -r requirements.txt
python -m pytest -q

# 2. Start Backend API
python -m uvicorn app.main:app --reload --port 8000

# 3. Frontend build & dev server (new terminal)
cd c:\Users\parar\Downloads\hackathon-demo\frontend
npm.cmd install
npm.cmd run build
npm.cmd run dev
```
