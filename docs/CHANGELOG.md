# Changelog — JourneyPulse AI 2.0

File-by-file summary of changes applied in-place on top of the v1.x baseline (original backup saved to `c:\Users\parar\Downloads\hackathon-demo\backup_v1`).

## Added Files
- `backend/app/security.py` — Env-driven CORS origin helper, upload size/type validation, token-bounded sensitive metadata key stripping (preserving `shipping_fee`), email & name masking, safe non-secret runtime config snapshot.
- `backend/app/auth.py` — Optional `X-API-Key` actor context (defaults to local-only demo mode with no hardcoded credentials) + stdlib PBKDF2-SHA256 password hashing helpers.
- `backend/app/simulator_engine.py` — Deterministic, transparent recovery scenario comparison engine with editable assumptions, formulas, uncertainty ranges, and explicit disclosures.
- `backend/app/assistant_engine.py` — Grounded deterministic AI Customer Assistant supporting payment error playbooks, delivery/shipping guidance, and product alternatives (English + Telugu/Tenglish).
- `backend/app/dispatch_engine.py` — Configurable SMTP email & Twilio SMS dispatcher enforcing approval, consent, and suppression checks (refuses cleanly when credentials are unset).
- `backend/app/payment_risk_pipeline.py` — Historical non-synthetic CSV payment-failure Logistic Regression holdout evaluator.
- `backend/tests/test_v2_features.py` — Unit & API tests for `POST /api/events`, idempotency, TZ normalization, batch limits, `GET /api/events/recent`, simulator math, Telugu+English NLP eval, AI Assistant, consent gating, RBAC auth, PII masking, audit trail, sample CSV, system status, and security helpers.
- `frontend/src/utils/formatters.js` — Currency, percentage, UTC-safe timestamp, relative time, email masking, byte formatting, and CSV size constant.
- `frontend/src/hooks/useLiveEvents.js` — Configurable HTTP polling hook with unmount cleanup, pause/resume, manual refresh, and connection state.
- `frontend/src/components/LiveActivityMonitor.jsx` — Activity feed screen backed by `GET /api/events/recent` with honest polling notice and manual synthetic test event trigger.
- `frontend/src/components/AIAssistant.jsx` — Session-grounded Customer Experience Assistant console for English and Telugu/Tenglish queries.
- `frontend/src/components/RecoverySimulator.jsx` — Interactive scenario comparison screen with Recharts chart, low/mid/high table, editable assumptions, and visible formulas.
- `frontend/src/components/DataSources.jsx` — CSV schema documentation derived from backend, validation, Replace vs Append upload toggle, sample CSV download, API payload example, and ingestion batch history.
- `frontend/src/components/Settings.jsx` — Read-only safe runtime status, DB counts, disclosures, and recovery audit trail.
- `docs/PROJECT_REPORT.md`, `docs/SYSTEM_ARCHITECTURE.md`, `docs/API_DOCUMENTATION.md`, `docs/DATABASE_SCHEMA.md`, `docs/TESTING_REPORT.md`, `docs/HACKATHON_PRESENTATION.md`, `docs/CHANGELOG.md`.

## Modified Files
- `backend/app/models.py` — Added `UniqueConstraint("event_uid", name="uq_events_event_uid")` on `JourneyEvent`, plus `IngestionBatch` (`ingestion_batches`) and `AuditEvent` (`audit_events`) tables.
- `backend/app/database.py` — Added safe duplicate-checking unique index migration for `events.event_uid` (`ux_events_event_uid`) without deleting existing rows.
- `backend/app/schemas.py` — Added `evidence_uids` to `ScoreFactor`, `is_hypothesis` to `CausalHypothesis`, and Pydantic contracts for events, activity feed, simulator, batches, audit, and system status.
- `backend/app/ingestion.py` — Added duplicate `event_uid` skipping & batch recording to CSV ingestion; added `ALLOWED_EVENT_TYPES`, `OPTIONAL_COLUMNS`, `_parse_tz_aware_utc`, `_recompute_session_summary`, and `ingest_api_events`.
- `backend/app/friction_engine.py` — Attached `evidence_uids` per score factor and `is_hypothesis: True` on causal hypotheses while preserving exact 4-dimension scoring logic.
- `backend/app/nlp_engine.py` — Upgraded to English + Telugu/Tenglish demo classifier (`token_pattern` supporting `\u0C00-\u0C7F`, `C=2.5` regularization, courier/SLA coverage) plus `GET /api/nlp/evaluation` held-out fixture evaluator while preserving `0.36` / `0.06` ambiguity fallback.
- `backend/app/main.py` — Bumped to `2.0.0`, replaced wildcard CORS with env-driven origins, added upload size validation, optional `ActorContext` on mutating endpoints, `AuditEvent` logging on recovery updates, and 6 new endpoints (`POST /api/events`, `GET /api/events/recent`, `POST /api/simulator/compare`, `GET /api/data/sample-csv`, `GET /api/system/status`, `GET /api/audit`).
- `frontend/index.html` — Updated title and brand favicon accent to match v2.0.
- `frontend/src/index.css` — Replaced horizontal tab styling with responsive deep-navy left sidebar analytics design system, focus-visible outlines, skeletons, modal dialog styles, and mobile drawer rules.
- `frontend/src/api.js` — Added helpers for `/api/events`, `/api/events/recent`, `/api/simulator/compare`, `/api/system/status`, `/api/audit`, `/api/data/sample-csv`, and improved Pydantic error array parsing.
- `frontend/src/App.jsx` — Upgraded to 9-item responsive sidebar shell, global `Synthetic Demo Data` badge, client-side CSV validation, Replace/Append upload toggle, login-aware refresh (no duplicate 401 banner), and retryable error banner.
- `frontend/src/components/ExecutiveDashboard.jsx` — Added loading skeletons, high-priority recovery queue table from live API sessions, funnel badges, and refined heuristic disclosures.
- `frontend/src/components/JourneyExplorer.jsx` — Added `risk_level` filter, clear separation of Observed Event Facts vs. Inferred Root-Cause Hypotheses, feedback NLP display in detail view, UTC-safe timestamps, keyboard row selection, and retry button.
- `frontend/src/components/FrictionIntelligence.jsx` — Added sorting, 4-dimension capped progress bars with `evidence_uids`, hypothesis badges, timestamps on evidence cards, and explicit heuristic/ambiguous disclosures.
- `frontend/src/components/RecoveryCenter.jsx` — Added evidence summary, masked emails, local-only `sent` status wording, dismiss confirmation modal, keyboard row selection, and fixed stale `sessions.length` dependency.
- `README.md` — Rewritten accurately for JourneyPulse AI 2.0 (corrected NLP threshold docs from `0.42/0.08` to actual `0.36/0.06`, documented actual root path and all v2 endpoints/disclosures).

## Deleted Files
- None. (Backup copy created outside repo root at `backup_v1`; `.git` and stray 0-byte `git` file untouched.)
