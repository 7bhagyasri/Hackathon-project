# JourneyPulse AI 2.0 — REST API Documentation

Base URL (local dev): `http://127.0.0.1:8000` (proxied at `/api` by Vite on port `5173`).
Optional header when `JOURNEYPULSE_API_KEY` is configured: `X-API-Key: <key>`.
Optional audit actor header: `X-Actor-Id: <operator-name>`.

## 1. Preserved v1.x Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/data/upload` | Multipart CSV upload (`file`, max 10 MB, `.csv` only) or synthetic demo load (`?demo=true&replace=true`). |
| `POST` | `/api/analyze` | Runs demo NLP, hybrid friction detection, prefix trajectories, and recovery generation. |
| `GET` | `/api/dashboard` | Aggregated KPIs, funnel stages, friction distribution, systemic fixes, disclosures. |
| `GET` | `/api/sessions` | Filterable list (`search`, `status`, `friction_category`, `risk_level`, `limit`). |
| `GET` | `/api/sessions/{session_ref}` | Full timeline, feedback NLP items, friction finding, and recovery draft by int ID or `session_key`. |
| `GET` | `/api/friction` | Friction findings sorted by risk score (`category`, `risk_level`, `min_score`, `include_none`). |
| `POST` | `/api/recovery/{recovery_id}` | Save edited subject/body/next action/status (`draft`/`approved`/`sent`/`dismissed`) and log `audit_events`. |
| `GET` | `/api/reports` | Executive summary JSON + generated markdown report + disclosures. |

## 2. New v2.0 Endpoints

### `POST /api/events`
Idempotently ingest a single event (`EventIngestItem`) or batch (`EventBatchRequest`, up to `JOURNEYPULSE_MAX_EVENT_BATCH`, default 500).

**Example batch payload:**
```json
{
  "batch_name": "storefront_checkout",
  "events": [
    {
      "event_uid": "evt-001",
      "session_key": "sess-1001",
      "customer_id": "cust-anon-42",
      "timestamp": "2026-12-19T10:15:00Z",
      "event_type": "payment_failed",
      "page": "/checkout/payment",
      "product_name": "NovaPhone 5G Pro",
      "cart_value": 499.0,
      "error_code": "CARD_DECLINED_3DS",
      "metadata": {"method": "card"}
    }
  ]
}
```
**Validation**: Requires timezone-aware ISO-8601 `timestamp` (normalized to UTC), non-negative `cart_value`, allowlisted `event_type`, and strips sensitive metadata keys.
**Response**: `{ message, batch_name, received, inserted, skipped_duplicates, rejected, sessions_touched, rejections[] }`.

### `GET /api/events/recent`
Query params: `limit` (1–200, default 50), `since` (optional timezone-aware ISO-8601), `event_type` (optional).
Sorted deterministically by `timestamp DESC, id DESC`. Includes `polling_note` clarifying HTTP polling.

### `POST /api/simulator/compare`
Deterministic scenario comparison under transparent assumptions. Accepts explicit `session_count` & `total_cart_value`, OR `session_id`, OR `friction_category` (defaults to all unpurchased sessions in SQLite).
**Response**: `{ disclosure, cohort_source, cohort, formulas[], scenarios[] }` where each scenario provides `low`, `mid`, and `high` breakdowns separating `expected_gross_value`, `expected_gross_margin`, `incentive_and_ops_cost`, and `estimated_net_value`.

### `GET /api/data/sample-csv`
Downloads a minimal synthetic CSV matching the exact `ingestion.py` schema (`journeypulse_sample_schema.csv`).

### `GET /api/system/status`
Returns safe non-secret runtime config, DB record counts, required/optional CSV columns, allowed event types, recent `ingestion_batches`, and active disclosures.

### `GET /api/audit`
Query param: `limit` (1–200, default 50). Returns recent `audit_events` for recovery draft edits, privacy masking, and account changes.

### `POST /api/recovery/{recovery_id}/dispatch`
Dispatches an `approved` + `customer_consent_verified` + non-suppressed recovery draft via configured SMTP (`email`) or Twilio (`sms`). Returns HTTP `400` if provider env vars are unset (never fabricates delivery).

### `GET /api/admin/suppression`, `POST /api/admin/suppression`
Manage customer opt-out / suppression entries (`email`, `phone`, `customer_id`).

### `POST /api/ml/evaluate-payment-model`
Uploads a non-synthetic historical labelled CSV (`>= 20` sessions) and evaluates a Logistic Regression payment-failure model on a chronological 75/25 holdout split. Refuses `is_synthetic=true` datasets.

### `POST /api/assistant/respond`
Grounded support assistant (`{ message, session_id? }`) returning `{ intent, language_detected, reply, grounded_facts[], suggested_actions[], disclosure }`.

### `GET /api/nlp/evaluation`
Evaluates the demo English + Telugu/Tenglish NLP classifier on separate held-out demonstration fixtures (`english_eval`, `telugu_eval`) with explicit non-production disclosures.

### `GET /api/auth/me`, `POST /api/auth/bootstrap`, `POST /api/auth/login`
Local demo mode runs unauthenticated when 0 accounts exist. Bootstrapping the initial `admin` creates PBKDF2-SHA256 credentials and returns a signed HMAC Bearer token.

### `GET /api/admin/users`, `POST /api/admin/users`, `POST /api/admin/privacy/mask-pii`
Admin-only RBAC endpoints to manage `admin` / `analyst` / `viewer` accounts and anonymize/mask stored session PII (`customer_name`, `customer_email`).
