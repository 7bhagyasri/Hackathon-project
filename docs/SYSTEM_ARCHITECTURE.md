# JourneyPulse AI 2.0 — System Architecture

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph Sources["Event & Data Sources"]
        CSV["CSV Batch Upload (max 10 MB)"]
        DEMO["Synthetic Demo Generator (150 sessions)"]
        API["Programmatic Events (POST /api/events)"]
    end

    subgraph Backend["FastAPI Backend (backend/app/)"]
        SEC["security.py & auth.py\n(CORS, Limits, Masking, API Key)"]
        ING["ingestion.py\n(Validation, UTC Norm, Idempotency)"]
        NLP["nlp_engine.py\n(TF-IDF + LogReg Demo)"]
        FRI["friction_engine.py\n(Rules + 4-Dim 0-100 Scorer)"]
        REC["recovery_engine.py\n(Margin-Aware Templates)"]
        SIM["simulator_engine.py\n(Deterministic Scenarios)"]
    end

    subgraph DB["SQLite + SQLAlchemy"]
        T1["sessions & events (unique event_uid)"]
        T2["feedback & friction_findings"]
        T3["recovery_actions"]
        T4["ingestion_batches & audit_events"]
    end

    subgraph Frontend["React 18 + Vite 5 UI (8 Screens)"]
        OV["Overview & Explorer"]
        FI["Friction Intelligence"]
        RC["Recovery Center (Human Review)"]
        LA["Live Activity (HTTP Polling)"]
        RS["Recovery Simulator"]
        DS["Data Sources & Settings"]
    end

    CSV --> SEC --> ING --> T1
    DEMO --> ING
    API --> SEC --> ING --> T4
    T1 --> NLP --> T2
    T1 --> FRI --> T2
    T2 --> REC --> T3
    T3 --> RC --> T4
    T1 --> LA
    SIM --> RS
    T1 --> OV
    T2 --> FI
    T4 --> DS
```

## 2. Key Architectural Decisions
1. **Non-destructive SQLite schema evolution**: `init_db()` runs `Base.metadata.create_all()` followed by `_ensure_sqlite_columns()`, checking for existing columns and duplicate `event_uid` values before adding `ux_events_event_uid`.
2. **Idempotent event identity**: `events.event_uid` enforces uniqueness across API batches and CSV uploads, returning inserted/skipped/rejected counts safely.
3. **Polling over fake streaming**: `useLiveEvents.js` polls `GET /api/events/recent` at user-configurable intervals (3s–30s), cleans up timers on unmount, and explicitly discloses that it is not WebSocket/SSE streaming.
4. **Separation of facts vs. hypotheses**: Event timelines render raw persisted facts (`event_uid`, `timestamp`, `page`, `error_code`), while root-cause suggestions carry `is_hypothesis: true` and UI hypothesis badges.
5. **Security & privacy defaults**: Wildcard CORS is replaced by env-configured origins (`JOURNEYPULSE_CORS_ORIGINS`), sensitive metadata keys (`password`, `card`, `cvv`, `token`, etc.) are stripped on ingest, email addresses are masked in the Recovery Center, and optional `X-API-Key` enforcement activates automatically when `JOURNEYPULSE_API_KEY` is set.

## 3. Component Boundaries
- **Implemented (v1.x)**: `demo_data.py`, `recovery_engine.py`, core `friction_engine.py`, `nlp_engine.py`, 4 original views.
- **Added / Upgraded (v2.0)**: `security.py`, `auth.py`, `simulator_engine.py`, API event ingestion & feed, `ingestion_batches`, `audit_events`, 8-screen sidebar UI, `useLiveEvents.js`, `formatters.js`.
- **Future**: External message broker (Kafka/Redis), WebSocket/SSE gateway, PostgreSQL + Alembic, full user auth/RBAC, ESP/CRM webhook connectors.
