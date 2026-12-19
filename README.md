# JourneyPulse AI 2.0

**An Explainable Customer Experience Friction Detection & Recovery Decision-Support Platform**

Core workflow:
`Collect journey signals → Detect friction → Explain evidence → Prioritize sessions → Compare recovery actions → Human-approved next step`

> **Important Prototype Disclosures**
> - **Synthetic Demo Data**: The bundled sample dataset (`backend/data/sample_journey_events.csv`, 150 sessions) is **100% synthetic demonstration data** (`SYN-CUST-*`, `@example-synthetic.test`), badged throughout the API and UI.
> - **Heuristic Friction Risk Indicator**: The 0–100 score is a transparent weighted **Friction Risk Indicator**, NOT a calibrated abandonment probability.
> - **Estimated Cart Value at Risk**: Sum of peak basket values in unpurchased sessions with friction — a business estimate, NOT guaranteed recoverable revenue.
> - **Demo NLP Classifier**: Feedback classification uses a lightweight TF-IDF + Logistic Regression model trained on curated **English + Telugu/Tenglish demonstration examples** (`CONFIDENCE_THRESHOLD = 0.36`, `MIN_MARGIN_THRESHOLD = 0.06` fallback to `ambiguous_or_unknown`). Held-out fixture accuracy is measurable via `GET /api/nlp/evaluation` on a small separate demo split, and it is **not production-validated**.
- **AI Customer Assistant**: Deterministic, session-grounded troubleshooting assistant (`POST /api/assistant/respond`) with no unverified external LLM claims.
- **Admin & RBAC**: Local demo mode runs without login when zero accounts exist; bootstrapping an admin via `POST /api/auth/bootstrap` enables PBKDF2-SHA256 login, HMAC session tokens, and role checks (`admin`, `analyst`, `viewer`).
> - **Scenario Simulator**: Simulator results are deterministic calculations from editable assumptions — **scenario estimates, not measured uplift or causal predictions**.
> - **Activity Feed**: The Live Activity Monitor uses **configurable HTTP polling** (`GET /api/events/recent`) over persisted SQLite events — NOT true WebSocket/SSE browser streaming.
> - **Human-in-the-Loop Recovery**: All drafts remain human-reviewed. The `sent` workflow status is stored locally in SQLite only; no external email/SMS dispatch is connected.

---

## 1. Repository Layout

```text
hackathon-demo/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app (v2.0.0), 22 REST endpoints, env-driven CORS & RBAC
│   │   ├── database.py          # SQLite + SQLAlchemy engine & safe non-destructive migrations
│   │   ├── models.py            # ORM tables + event_uid uniqueness, users, batches, audit_events
│   │   ├── schemas.py           # Pydantic v2 request/response contracts
│   │   ├── demo_data.py         # Deterministic 150-session synthetic CSV generator
│   │   ├── ingestion.py         # CSV validation/sessionization + idempotent API event ingestion
│   │   ├── nlp_engine.py        # TF-IDF + LogReg EN+TE demo classifier + held-out fixture eval
│   │   ├── assistant_engine.py  # Grounded deterministic payment/delivery/product assistant
│   │   ├── friction_engine.py   # Hybrid rules, 4-dim capped 0-100 scorer, evidence_uids, hypotheses
│   │   ├── recovery_engine.py   # Margin-aware recovery templates & alternative product mapping
│   │   ├── simulator_engine.py  # Deterministic recovery scenario comparison & visible formulas
│   │   ├── security.py          # Env CORS, upload size/type checks, metadata sanitizer, email masking
│   │   └── auth.py              # PBKDF2-SHA256, HMAC session tokens, X-API-Key & RBAC guards
│   ├── data/
│   │   └── sample_journey_events.csv
│   ├── tests/
│   │   ├── test_pipeline.py     # Existing regression test suite
│   │   └── test_v2_features.py  # New v2 tests (events, feed, simulator, security, audit)
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.jsx              # Responsive deep-navy sidebar shell (8 screens) + top toolbar
│       ├── api.js               # Request helpers using VITE_API_BASE with explicit errors
│       ├── constants.js         # Category colors/labels & synthetic step-through fixture
│       ├── index.css            # Light analytics theme tokens, navy sidebar, responsive layout
│       ├── hooks/
│       │   └── useLiveEvents.js # Configurable HTTP polling hook with cleanup & pause/resume
│       ├── utils/
│       │   └── formatters.js    # Currency, UTC-safe dates, email masking, upload validation
│       └── components/
│           ├── ExecutiveDashboard.jsx
│           ├── JourneyExplorer.jsx
│           ├── FrictionIntelligence.jsx
│           ├── AIAssistant.jsx
│           ├── RecoveryCenter.jsx
│           ├── LiveActivityMonitor.jsx
│           ├── RecoverySimulator.jsx
│           ├── DataSources.jsx
│           └── Settings.jsx
└── docs/
    ├── PROJECT_REPORT.md
    ├── SYSTEM_ARCHITECTURE.md
    ├── API_DOCUMENTATION.md
    ├── DATABASE_SCHEMA.md
    ├── TESTING_REPORT.md
    ├── HACKATHON_PRESENTATION.md
    └── CHANGELOG.md
```

---

## 2. Startup & Testing Instructions

### Backend (FastAPI + SQLite)
```powershell
cd backend
python -m pip install --no-binary sqlalchemy "sqlalchemy==2.0.38"
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
OpenAPI docs: `http://127.0.0.1:8000/docs`

### Frontend (React 18 + Vite 5)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
Open: `http://localhost:5173`

### Tests & Production Build
```powershell
# Backend tests
cd backend
python -m pytest -q

# Frontend build
cd frontend
npm.cmd run build
```

---

## 3. Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `JOURNEYPULSE_DB_URL` | `sqlite:///.../backend/journeypulse.db` | SQLAlchemy database URL |
| `JOURNEYPULSE_CORS_ORIGINS` | `localhost:5173,127.0.0.1:5173,localhost:4173,127.0.0.1:4173` | Comma-separated allowed CORS origins |
| `JOURNEYPULSE_ENV` | `development` | Environment label shown in Settings |
| `JOURNEYPULSE_API_KEY` | *(unset — local demo mode)* | Optional API key required as `X-API-Key` on mutating endpoints |
| `JOURNEYPULSE_MAX_UPLOAD_BYTES` | `10485760` (10 MB) | Maximum CSV upload byte size |
| `JOURNEYPULSE_MAX_EVENT_BATCH` | `500` | Maximum events accepted per `POST /api/events` batch |
| `VITE_API_BASE` | `""` (same-origin Vite proxy) | Backend origin for standalone production frontend builds |

---

## 4. Feature Status: Implemented vs. Proposed

- **Existing implemented (v1.x, preserved)**: CSV upload & sessionization, synthetic 150-session demo, TF-IDF + LogReg NLP demo classifier (with pure-NumPy fallback), 4-dimension non-double-counting friction scorer, prefix playback, margin-aware recovery drafts, SQLite persistence, executive dashboard & report.
- **Newly implemented (v2.0)**: Responsive 8-screen deep-navy sidebar workspace, idempotent `POST /api/events` ingestion with timezone normalization & unique constraint migration, `GET /api/events/recent` polling feed + `LiveActivityMonitor.jsx`, deterministic `simulator_engine.py` + `POST /api/simulator/compare` + `RecoverySimulator.jsx`, `DataSources.jsx` + `GET /api/data/sample-csv`, `Settings.jsx` + `GET /api/system/status`, `audit_events` + `GET /api/audit`, `ingestion_batches`, env-driven CORS, upload size limits, metadata sensitive-key stripping, email masking, and `test_v2_features.py`.
- **Proposed / Future**: True browser JS event SDK + authenticated WebSocket/SSE stream, production-labelled multi-language NLP evaluation, Alembic migrations + PostgreSQL deployment, multi-tenant RBAC login flow, consent/suppression-checked ESP/CRM dispatch integration, and randomized A/B holdout tracking.
