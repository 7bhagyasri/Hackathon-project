# JourneyPulse AI 2.0 — Hackathon Presentation Guide

## 1. Slide Deck Outline (8 Slides)

1. **Title**: JourneyPulse AI 2.0 — Explainable Customer Experience Friction Detection & Recovery Decision-Support Platform.
2. **Problem**: E-commerce teams see *aggregate abandonment*, not *why individual sessions stalled* or *which low-cost intervention fits best*.
3. **Workflow**: Collect journey signals → Detect friction → Explain evidence → Prioritize sessions → Compare recovery actions → Human-approved next step.
4. **Live Product Demo (8-Screen Workspace)**: Overview → Journey Explorer → Friction Intelligence → Recovery Center → Live Activity → Recovery Simulator → Data Sources → Settings.
5. **Explainable Intelligence Architecture**: 4 capped dimensions (Outcome 0–30, Payment Gate 0–35, Hesitation 0–20, Cart Value & Escalation 0–15) linked to exact `event_uid`s; demo English TF-IDF + LogReg NLP with ambiguity fallback.
6. **Recovery Simulator & Margin Awareness**: Compare payment retry links, delivery clarification, FAQ assist, callbacks, free shipping, and selective discounts under transparent, editable assumptions.
7. **Responsible AI & Security Posture**: Synthetic demo badging, heuristic (not probability) disclosures, PII masking, sensitive metadata stripping, idempotent event ingestion, human-in-the-loop approval + audit trail.
8. **Roadmap**: First-party browser SDK + WebSocket/SSE, multi-language labelled NLP dataset, PostgreSQL + Alembic, RBAC auth, consent-checked ESP/CRM dispatch, and A/B holdout measurement.

## 2. 3-Minute Demo Pitch Script
- **0:00–0:25 (Hook)**: Frame the problem — teams over-discount because they can't distinguish a declined card from a delivery fee shock.
- **0:25–0:55 (Overview & Data Sources)**: Point out the `Synthetic Demo Data` badge and show real KPIs, funnel conversion, and high-priority queue.
- **0:55–1:30 (Journey Explorer & Friction Intelligence)**: Open a payment failure session; contrast **Observed Facts** (`event_uid` timeline) against **Inferred Root-Cause Hypothesis** and the 4-dimension 0–100 indicator breakdown.
- **1:30–2:00 (Live Activity)**: Show persisted events via configurable HTTP polling (be honest: polling over SQLite, not fake streaming); click **Send Synthetic Test Event** to verify idempotent `POST /api/events`.
- **2:00–2:30 (Recovery Simulator)**: Adjust gross margin or response assumptions and show the separated gross value, cost, and net value range labelled as a scenario estimate.
- **2:30–3:00 (Recovery Center & Settings)**: Edit a recovery draft, approve it (human review required, `sent` is local-only), and open Settings to show the recorded audit trail.

## 3. Anticipated Judge Q&A
- **Q: Is the 0–100 score an abandonment probability?**
  - *A*: No — it is explicitly labelled a heuristic Friction Risk Indicator across 4 mutually exclusive capped dimensions so teams can inspect every point.
- **Q: Is Live Activity real-time WebSocket streaming?**
  - *A*: No — it is honest, configurable HTTP polling over persisted SQLite events (`GET /api/events/recent`). True streaming requires a browser event SDK and WebSocket/SSE broker on the roadmap.
- **Q: Are simulator numbers proven uplift?**
  - *A*: No — they are deterministic scenario estimates calculated from visible editable assumptions, paired with a recommendation to run a controlled A/B test.
- **Q: Does it automatically email customers?**
  - *A*: No — all drafts stay human-reviewed, `sent` is stored locally in SQLite only, and edits/approvals are logged in `audit_events`.
