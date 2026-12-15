# JourneyPulse AI

**Explainable Customer Journey Friction Detection and Recovery Assistant**

> **Important Prototype Disclosures**
> - The bundled sample dataset (`backend/data/sample_journey_events.csv`) is **100% synthetic demonstration data** and is explicitly badged as synthetic throughout the API and UI.
> - Friction Risk Scores (0–100) are **heuristic weighted Friction Risk Indicators**, not calibrated statistical conversion probabilities.
> - Cart Value at Risk is a **heuristic business estimate** (sum of peak basket values in unpurchased sessions), not guaranteed recoverable revenue.
> - Feedback NLP classification uses a **lightweight demonstration TF-IDF + Logistic Regression model** trained on a small curated sample dataset and is **not production-validated**.

---

## 1. Architecture & Project Structure

```text
hackathon-demo/
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app, CORS, logging, 8 REST endpoints
│   │   ├── database.py         # SQLite + SQLAlchemy engine & session management
│   │   ├── models.py           # ORM tables: sessions, events, feedback, friction_findings, recovery_actions
│   │   ├── schemas.py          # Pydantic request/response contracts
│   │   ├── demo_data.py        # Deterministic ~150-session synthetic CSV generator
│   │   ├── ingestion.py        # CSV validation, sessionization, feature extraction
│   │   ├── nlp_engine.py       # TF-IDF + LogisticRegression classifier + ambiguity fallback
│   │   ├── friction_engine.py  # Hybrid rules + non-double-counting 0-100 scorer + event evidence
│   │   └── recovery_engine.py  # Friction-to-intervention mapping + editable outreach drafts
│   ├── data/
│   │   └── sample_journey_events.csv
│   ├── tests/
│   │   └── test_pipeline.py
│   └── requirements.txt
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx
        ├── api.js
        └── components/
            ├── ExecutiveDashboard.jsx
            ├── JourneyExplorer.jsx
            ├── FrictionIntelligence.jsx
            └── RecoveryCenter.jsx
```

### End-to-End Workflow
`CSV Upload / Synthetic Demo` → `Validate Schema & Types (Pandas)` → `Sessionize & Extract Features` → `Persist Events & Sessions (SQLite)` → `TF-IDF + LogReg Feedback NLP` → `Hybrid Behaviour Friction Detection & Weighted Risk Scoring (0-100)` → `Evidence & Root Cause Generation` → `Editable Recovery Recommendations` → `Executive Dashboard & Drill-Down UI`.

---

## 2. Technical Reasoning & Trade-offs (Judge-Ready)

1. **Frontend: React + Vite + Recharts**
   - *Why*: Fast local HMR, clean component separation for the 4 operational screens, declarative SVG charts via Recharts without heavy BI suites.
   - *Alternatives considered*: Streamlit (faster for single-page data apps, less flexible for multi-screen operational workflows & custom inline recovery editing); Next.js (unnecessary SSR overhead for a local prototype).
   - *Limitations*: Built as a single-workspace client SPA without multi-tenant auth.

2. **Backend & Data: FastAPI + Pandas + SQLite/SQLAlchemy**
   - *Why*: Pydantic enforces strict API contracts, Pandas cleanly validates/sorts/sessionizes event CSVs, and SQLite + SQLAlchemy provides zero-config file persistence across restarts.
   - *Alternatives considered*: PostgreSQL (overkill setup for a 3-hour hackathon); in-memory JSON (loses edits and data on restart).
   - *Limitations*: SQLite single-writer lock is ideal for prototype/single-node traffic, not high-concurrency production ingestion.

3. **Intelligence Engine: Hybrid Deterministic Rules + Transparent Weighted Scoring**
   - *Why*: Every finding points to exact `event_uid` timestamps and a 4-dimension score breakdown (Outcome `0–30`, Payment Gate `0–35`, Pre-Payment Hesitation `0–20`, Cart Value & Escalation `0–15`). Using mutually exclusive tiers prevents double-counting correlated retries (e.g., 5 payment retries still cap at the repeated-failure tier of 35 pts).
   - *Alternatives considered*: Black-box GBDT/neural classifier (requires large real labelled historical datasets and obscures why an action is recommended).
   - *Limitations*: Heuristic weights are domain-calibrated priors and should be tuned on historical conversion outcomes before production use.

4. **NLP: Scikit-learn TF-IDF + Logistic Regression**
   - *Why*: Trains in milliseconds on CPU, zero external model weights or GPU needed, outputs class probabilities for low-confidence ambiguity detection (`ambiguous_or_unknown` when probability `< 0.42` or margin `< 0.08`).
   - *Alternatives considered*: Transformer embeddings / LLM API classification (heavy dependencies or external latency/cost).
   - *Limitations*: Small demonstration training set; domain slang or unseen languages fall back to `ambiguous_or_unknown`.

5. **Recovery Engine: Evidence-Templated Personalization (No Required LLM API)**
   - *Why*: Works 100% offline/zero-cost using real session facts (customer name, product, cart value, payment error code), with human-in-the-loop editing saved to SQLite.
   - *Alternatives considered*: Mandatory OpenAI/Gemini generation (introduces API key failure modes and hallucination risk).

---

## 3. Startup Instructions

### Backend (FastAPI + SQLite)
```powershell
cd c:\Users\MOHITHA\hackathon-demo\backend
python -m pip install --no-binary sqlalchemy "sqlalchemy==2.0.38"
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
API docs (Swagger UI): `http://127.0.0.1:8000/docs`

> **Windows Application Control Note**: On systems where Windows Application Control blocks newly downloaded compiled `.pyd` binaries (`sqlalchemy 2.1` Cython extensions or `scikit-learn`/`scipy` DLLs), install pure-Python `sqlalchemy==2.0.38` with `--no-binary sqlalchemy`. `nlp_engine.py` automatically detects if `scikit-learn` DLLs are blocked and runs an equivalent pure-Python + NumPy TF-IDF (1–2 n-grams) + Multinomial Logistic Regression model while disclosing the runtime mode.

### Frontend (React + Vite)
```powershell
cd c:\Users\MOHITHA\hackathon-demo\frontend
$env:PATH = "C:\Program Files\nodejs;$env:PATH"
npm.cmd install
npm.cmd run dev
```
> Use `npm.cmd` in PowerShell if execution policy blocks `npm.ps1`.
Open: `http://localhost:5173`

### Shutdown Instructions
- **Interactive terminals**: Press `Ctrl + C` in both the Backend (`uvicorn`) and Frontend (`vite`) terminal windows.
- **If running in background (PowerShell)**:
  ```powershell
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "uvicorn app.main:app|vite" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  ```

### Environment Variables & Persistence Requirements (Deployment Readiness)
- **Backend environment variables**:
  - `JOURNEYPULSE_DB_URL` *(optional)*: SQLAlchemy connection URL. Defaults to `sqlite:///.../backend/journeypulse.db`.
- **Frontend environment variables**:
  - `VITE_API_BASE` *(optional)*: Backend base URL for production builds when frontend is served separately from Vite's dev proxy (defaults to `""` same-origin/proxy).
- **Persistence requirement**: Mount persistent storage for `backend/journeypulse.db` (or set `JOURNEYPULSE_DB_URL` to a managed PostgreSQL/persistent volume path) so sessions, events, feedback, friction findings, and edited recovery actions survive container/process restarts. Do not deploy on ephemeral container filesystems without persistent disk.

---

## 4. REST API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/data/upload` | Upload CSV (`file` multipart) or load synthetic demo (`?demo=true&replace=true`). Validates required columns, timestamps, and non-negative cart values. |
| `POST` | `/api/analyze` | Runs NLP feedback classification, hybrid friction detection, risk scoring, and recovery draft generation; persists results to SQLite. |
| `GET` | `/api/dashboard` | Returns KPIs, friction category distribution, funnel analytics, and heuristic Cart Value at Risk. |
| `GET` | `/api/sessions` | Lists sessions with optional `search`, `status`, `friction_category`, `risk_level` filters. |
| `GET` | `/api/sessions/{id}` | Returns full chronological event timeline, feedback, friction explanation, and recovery action. |
| `GET` | `/api/friction` | Lists friction findings sorted by risk indicator with score breakdowns and event evidence. |
| `POST` | `/api/recovery/{id}` | Saves edited recovery subject, message draft, next business action, and workflow status (`draft`/`approved`/`sent`/`dismissed`) to SQLite. |
| `GET` | `/api/reports` | Generates live executive summary metrics, disclosures, and markdown report. |

---

## 5. Known Limitations

1. **Synthetic Demo & Heuristic Weights**: Risk scores and NLP model are demonstration-grade heuristics/prototypes until calibrated on historical production conversion data.
2. **Batch CSV Ingestion**: Designed for CSV batch uploads rather than real-time streaming webhooks (e.g., Kafka/Segment).
3. **No Automated Email/SMS Dispatch**: Recovery Center persists approved/sent workflow states locally in SQLite rather than integrating with external ESP/CRM gateways (SendGrid/Twilio).
4. **Single-Tenant Prototype**: No user authentication or role-based access control.

---

## 6. Hackathon Demo Script (3–4 Minutes)

1. **Hook (20s)**: "E-commerce teams know *how many* carts abandon, not *why*—or what to say to recover them. JourneyPulse AI turns raw event logs into explainable friction root causes and ready-to-send recovery actions."
2. **Load & Analyze (40s)**: Click **Load Synthetic Demo** (point out the clear *Synthetic Demo* badge). Mention it ingests 150 realistic sessions into SQLite and runs the full hybrid pipeline.
3. **Executive Dashboard (40s)**: Show Total Sessions, Abandoned Sessions, High-Risk Sessions, Estimated Cart Value at Risk (explicitly labelled an estimate), Friction Distribution chart, and Conversion Funnel drop-off.
4. **Journey Explorer (30s)**: Click a high-risk payment failure session to show the chronological timeline (`add_to_cart` → `checkout_start` → `payment_failed` with `CARD_DECLINED_3DS`).
5. **Friction Intelligence (40s)**: Open Friction Intelligence to show the 0–100 Friction Risk Indicator, non-double-counting score breakdown, exact `event_uid` evidence, and TF-IDF + LogisticRegression feedback tag with model disclosure.
6. **Recovery Center & Persistence (40s)**: Jump to Recovery Action, edit the personalized outreach draft, click **Approve Recovery Action**, and explain it persists in SQLite across restarts—no external LLM API required.

---

## 7. Presentation Outline (7 Slides)

1. **Problem**: High cart abandonment & silent checkout friction without root-cause visibility.
2. **Solution**: JourneyPulse AI — end-to-end ingestion, explainable friction intelligence, and actionable recovery.
3. **Live Demo**: Dashboard → Timeline → Evidence → Editable Recovery Draft.
4. **Hybrid AI/ML Architecture**: Behaviour rules + non-double-counting 0–100 risk indicator + TF-IDF/LogReg NLP.
5. **Responsible & Transparent AI**: Synthetic data labelling, heuristic disclosures, ambiguity fallback, zero fabricated probabilities.
6. **Business Impact**: Prioritized outreach queue focused on highest estimated cart value at risk.
7. **Roadmap**: Real-time webhook ingestion, CRM/ESP integration, and historical weight calibration.

---

## 8. Likely Judge Questions & Accurate Answers

- **Q: Is your risk score a calibrated probability of abandonment?**
  - *A*: No, and we explicitly label it a **0–100 Friction Risk Indicator**. It is a transparent weighted heuristic across 4 non-overlapping dimensions (outcome, payment gate, hesitation, cart value/escalation) designed for operational prioritization and full explainability.
- **Q: How do you prevent inflated scores when a user clicks retry five times?**
  - *A*: Our scoring engine uses mutually exclusive tier caps per dimension. Multiple payment failures map once to the `repeated_payment_failures_2plus` tier (+35 pts max) rather than multiplying points per retry.
- **Q: Does this break if no LLM API key is configured?**
  - *A*: No. Recovery drafts are generated deterministically from real session attributes (customer name, product, cart value, error code) and remain fully editable in the UI.
- **Q: How do you handle noisy or unclear customer feedback?**
  - *A*: Our TF-IDF + Logistic Regression classifier checks both minimum token length and probability margin (`>= 0.42` confidence and `>= 0.08` margin over runner-up), safely labelling uncertain inputs as `ambiguous_or_unknown`.
- **Q: How can we be sure insights come from real backend processing and persist?**
  - *A*: Every chart, timeline, finding, and recovery edit is served from SQLite via FastAPI endpoints (`GET /api/dashboard`, `POST /api/recovery/{id}`, etc.) and verified by automated pytest tests including simulated database engine restarts.
