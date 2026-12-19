# JourneyPulse AI 2.0 — Database Schema & Migrations

Persistence uses SQLite + SQLAlchemy (`backend/app/models.py` and `backend/app/database.py`).

## 1. Tables

| Table | Purpose | Key Constraints / Indexes |
|---|---|---|
| `sessions` | Sessionized customer journeys with aggregate features | `id` PK, `session_key` UNIQUE + indexed, `customer_id` indexed, `purchase_status` indexed |
| `events` | Chronological observed journey events | `id` PK, `session_id` FK → `sessions.id` (CASCADE), `event_uid` **UNIQUE** (`uq_events_event_uid` / `ux_events_event_uid`) + indexed, `timestamp` indexed, `event_type` indexed |
| `feedback` | Free-text feedback & demo NLP classification | `id` PK, `session_id` FK → `sessions.id` (CASCADE) |
| `friction_findings` | One explainable friction finding per session | `id` PK, `session_id` UNIQUE FK → `sessions.id` (CASCADE), `primary_category`, `risk_score`, `risk_level` indexed |
| `recovery_actions` | Editable, human-reviewed recovery draft per session | `id` PK, `session_id` UNIQUE FK → `sessions.id` (CASCADE), `priority`, `status` indexed |
| `ingestion_batches` *(New v2.0)* | Audit metadata for CSV uploads, synthetic demo loads, and API event batches | `id` PK, `batch_name` indexed, `created_at` indexed |
| `audit_events` *(New v2.0)* | Local audit log for recovery edits, dispatches, suppression, and account transitions | `id` PK, `action_type` indexed, `entity_id` indexed, `created_at` indexed |
| `user_accounts` *(New v2.0)* | PBKDF2-SHA256 operator accounts with RBAC role (`admin`, `analyst`, `viewer`) | `id` PK, `username` UNIQUE + indexed |
| `suppression_list` *(New v2.0)* | Customer opt-out / suppression identifiers (`email`, `phone`, `customer_id`) | `id` PK, `identifier` UNIQUE + indexed |

## 2. Entity Relationships
- `sessions` 1 — * `events`
- `sessions` 1 — * `feedback`
- `sessions` 1 — 0..1 `friction_findings`
- `sessions` 1 — 0..1 `recovery_actions`
- `ingestion_batches` and `audit_events` are append-only operational tables.

## 3. Non-Destructive Migration Strategy
- Existing tables are never dropped or wiped on startup.
- `init_db()` runs `Base.metadata.create_all(bind=engine)` to create any missing tables (`ingestion_batches`, `audit_events`).
- `_ensure_sqlite_columns()` inspects `PRAGMA table_info(...)` and adds newly introduced columns via `ALTER TABLE` only if absent.
- Before creating unique index `ux_events_event_uid` on legacy SQLite databases, `_ensure_sqlite_columns()` queries for duplicate `event_uid` rows. If duplicates exist, it logs a warning and skips index creation without deleting user data.

## 4. Backup & Rollback Notes
- Back up `backend/journeypulse.db` before running migrations against real data.
- A full copy of the v1.x source files prior to the v2.0 upgrade was saved at `c:\Users\parar\Downloads\hackathon-demo\backup_v1`.
