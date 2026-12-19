# JourneyPulse AI 2.0 — Project Report

## 1. Abstract
JourneyPulse AI 2.0 is an explainable customer experience friction detection and recovery decision-support platform built for e-commerce operations teams. It ingests batch CSV logs or idempotent API events, applies deterministic behavioural rules alongside a demonstration English NLP classifier, ranks sessions using a transparent 0–100 heuristic Friction Risk Indicator, compares hypothetical recovery interventions under explicit assumptions, and routes editable recovery drafts through a human-reviewed local workflow with audit logging.

## 2. Problem Statement & Motivation
E-commerce teams frequently track aggregate cart abandonment rates but lack timely, session-level insight into *why* customers stopped and *what* responsible recovery step makes economic sense. Black-box abandonment probabilities obscure root causes and risk unnecessary blanket discounting when a zero-cost fix (such as an alternate payment link or clearer shipping ETA) may address the observed blocker.

## 3. Objectives
1. Preserve reliable CSV ingestion and deterministic sessionization while adding idempotent event ingestion (`POST /api/events`).
2. Produce auditable, non-double-counting friction findings linked to exact `event_uid` timestamps.
3. Clearly separate **observed event facts** from **inferred root-cause hypotheses**.
4. Support transparent, assumption-driven comparison of recovery options without overclaiming uplift.
5. Maintain strict human-in-the-loop review and local audit logging before any future external dispatch.
6. Communicate all prototype boundaries honestly (synthetic demo data, heuristic scores, demo NLP model, HTTP polling).

## 4. Methodology & Feature Classification

| Layer | Status | Approach |
|---|---|---|
| CSV Ingestion & Sessionization | Existing (v1.x, hardened v2.0) | UTF-8 CSV validation, 10 MB limit, 30-min gap sessionization, duplicate `event_uid` skipping |
| API Event Ingestion | New (v2.0) | `POST /api/events` (single or batch ≤ 500), timezone-aware UTC normalization, metadata sanitization |
| Friction Detection & Scoring | Existing (v1.x, refined v2.0) | 4 mutually exclusive capped dimensions: Outcome (0–30), Payment Gate (0–35), Hesitation (0–20), Cart Value & Escalation (0–15); explicit `evidence_uids` |
| Feedback NLP | Existing (v1.x, clarified v2.0) | TF-IDF (1–2 n-grams) + Logistic Regression on 36 curated English examples; ambiguity fallback (`< 0.36` confidence or `< 0.06` margin) |
| Recovery Simulator | New (v2.0) | Deterministic low/mid/high scenario calculations separating gross value, cost, and net value with visible formulas |
| Live Activity Feed | New (v2.0) | Bounded SQLite polling (`GET /api/events/recent`) with configurable interval, pause/resume, and manual refresh |
| Security & Audit Foundation | New (v2.0) | Env-driven CORS, optional `X-API-Key` actor context, PBKDF2-SHA256 helpers, `audit_events`, email masking |

## 5. Modules Implemented
- **Frontend (8 screens)**: Overview, Journey Explorer, Friction Intelligence, Recovery Center, Live Activity, Recovery Simulator, Data Sources, Settings.
- **Backend (14 REST endpoints)**: 8 preserved v1.x endpoints + 6 new v2.0 endpoints (`/api/events`, `/api/events/recent`, `/api/simulator/compare`, `/api/data/sample-csv`, `/api/system/status`, `/api/audit`).

## 6. Results & Honest Limitations
- **Measured runtime test results in this environment**: Not executed yet on this host because `python`, `node`, and `git` binaries are not installed on PATH (see [TESTING_REPORT.md](TESTING_REPORT.md) for exact static checks performed and commands to run locally).
- **Synthetic demo data**: Bundled 150-session dataset is entirely synthetic; KPI values shown when demo mode is active do not represent real customer revenue or conversions.
- **Heuristic risk scoring**: Weights are domain priors requiring calibration against real historical conversion data.
- **Demo NLP classifier**: Trained on 36 curated English sentences; multilingual/Telugu performance is not evaluated.
- **Simulator**: Scenario estimates reflect user-editable assumptions, not causal uplift predictions.
- **Single-node persistence**: SQLite is suited to local prototype usage rather than high-concurrency distributed traffic.
- **No external messaging**: Email/SMS dispatch is intentionally disabled; `sent` is a local SQLite workflow state.

## 7. Future Scope (Proposed — Not Implemented)
1. First-party browser event SDK feeding an authenticated message queue and WebSocket/SSE stream.
2. Separate labelled, multi-language evaluation dataset and calibration pipeline for NLP and risk weights.
3. PostgreSQL + Alembic schema migrations and multi-tenant RBAC authentication.
4. Consent- and suppression-aware ESP/CRM integration with explicit human sign-off gates.
5. Controlled A/B holdout tracking to measure real incremental lift versus simulator assumptions.

## 8. Conclusion
JourneyPulse AI 2.0 delivers an auditable, privacy-minded, end-to-end decision-support workspace for customer friction analysis and human-reviewed recovery planning, prioritizing transparency over inflated AI claims.
