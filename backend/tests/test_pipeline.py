"""Automated backend & pipeline test suite for JourneyPulse AI."""

import io
import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import Base, get_db  # noqa: E402
from app.demo_data import generate_synthetic_journey_df  # noqa: E402
from app.main import app  # noqa: E402
from app.nlp_engine import NLP_MODEL_DISCLOSURE, classify_feedback  # noqa: E402


@pytest.fixture()
def isolated_client(tmp_path):
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_journeypulse.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, db_url, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_invalid_csv_uploads(isolated_client):
    client, _, _ = isolated_client

    # 1. No file and no demo flag
    resp = client.post("/api/data/upload")
    assert resp.status_code == 400

    # 2. Non-CSV extension
    resp = client.post(
        "/api/data/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400
    assert "Only .csv" in resp.json()["detail"]

    # 3. Empty CSV
    resp = client.post(
        "/api/data/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert resp.status_code == 400

    # 4. Missing required columns
    resp = client.post(
        "/api/data/upload",
        files={"file": ("bad_cols.csv", b"session_id,page\nS1,/home\n", "text/csv")},
    )
    assert resp.status_code == 400
    assert "Missing required column" in resp.json()["detail"]

    # 5. Invalid timestamp
    bad_ts = b"customer_id,timestamp,event_type,cart_value\nC1,not-a-date,page_view,10\n"
    resp = client.post(
        "/api/data/upload",
        files={"file": ("bad_ts.csv", bad_ts, "text/csv")},
    )
    assert resp.status_code == 400
    assert "timestamp" in resp.json()["detail"].lower()

    # 6. Negative cart_value
    neg_cart = b"customer_id,timestamp,event_type,cart_value\nC1,2026-12-10T10:00:00,add_to_cart,-25\n"
    resp = client.post(
        "/api/data/upload",
        files={"file": ("neg.csv", neg_cart, "text/csv")},
    )
    assert resp.status_code == 400
    assert "negative" in resp.json()["detail"].lower()


def test_sessionization_without_session_id_and_event_ordering(isolated_client):
    client, _, _ = isolated_client

    # Out-of-order events for C1 across two sessions (>30 min gap)
    csv_data = (
        "customer_id,customer_name,timestamp,event_type,page,product_name,cart_value,error_code,feedback_text\n"
        "C1,Maya Patel,2026-12-10T10:05:00,checkout_start,/checkout,Keyboard,120.0,,\n"
        "C1,Maya Patel,2026-12-10T10:00:00,add_to_cart,/product,Keyboard,120.0,,\n"
        "C1,Maya Patel,2026-12-10T10:06:00,payment_failed,/checkout/payment,Keyboard,120.0,CARD_DECLINED_3DS,Card failed 3D Secure verification twice\n"
        "C1,Maya Patel,2026-12-10T12:00:00,page_view,/home,Keyboard,0.0,,\n"
    ).encode("utf-8")

    up = client.post("/api/data/upload", files={"file": ("raw.csv", csv_data, "text/csv")})
    assert up.status_code == 200
    body = up.json()
    assert body["rows_ingested"] == 4
    assert body["sessions_created_or_updated"] == 2

    an = client.post("/api/analyze", json={"reanalyze_all": True})
    assert an.status_code == 200
    assert an.json()["sessions_analyzed"] == 2

    sessions = client.get("/api/sessions").json()
    assert len(sessions) == 2

    # Check chronological ordering & payment failure detection on the checkout session
    pay_sess = next(s for s in sessions if s["payment_failures"] == 1)
    detail = client.get(f"/api/sessions/{pay_sess['id']}").json()
    assert detail["event_sequence"] == ["add_to_cart", "checkout_start", "payment_failed"]
    assert detail["max_time_gap_seconds"] == 300.0
    assert detail["friction"]["primary_category"] == "payment_friction"
    assert 0 <= detail["friction"]["risk_score"] <= 100
    assert detail["friction"]["risk_score"] >= 60  # high risk due to checkout abandon + payment failure
    assert len(detail["friction"]["evidence"]) >= 1
    assert any(e["error_code"] == "CARD_DECLINED_3DS" for e in detail["friction"]["evidence"])


def test_nlp_classification_and_ambiguity_safety():
    from app.nlp_engine import get_feedback_classifier

    model = get_feedback_classifier()
    probs = model.predict_proba(["card failed verification", "shipping cost too high"])
    assert probs.shape == (2, 5)
    for row in probs:
        assert abs(float(row.sum()) - 1.0) < 1e-6

    # Unseen paraphrases across all 5 classes
    pay = classify_feedback("Checkout gateway froze and UPI payment failed twice")
    assert pay["predicted_theme"] == "payment_issue"
    assert pay["is_ambiguous"] is False
    assert 0.36 <= pay["confidence"] <= 1.0
    assert pay["model_disclosure"] == NLP_MODEL_DISCLOSURE

    pay2 = classify_feedback("Credit card declined with OTP error during billing")
    assert pay2["predicted_theme"] == "payment_issue"
    assert pay2["is_ambiguous"] is False

    deliv = classify_feedback("Shipping fees jumped too high and delivery window is unclear")
    assert deliv["predicted_theme"] == "delivery_concern"
    assert deliv["is_ambiguous"] is False

    deliv2 = classify_feedback("Courier dispatch timeline and return pickup SLA missing")
    assert deliv2["predicted_theme"] == "delivery_concern"
    assert deliv2["is_ambiguous"] is False

    prod = classify_feedback("Not sure if Pro or Standard model fits my laptop compatibility")
    assert prod["predicted_theme"] == "product_confusion"
    assert prod["is_ambiguous"] is False

    prod2 = classify_feedback("Sizing chart and technical specifications are confusing")
    assert prod2["predicted_theme"] == "product_confusion"
    assert prod2["is_ambiguous"] is False

    rec = classify_feedback("Suggested alternatives were irrelevant to my search query")
    assert rec["predicted_theme"] == "recommendation_mismatch"
    assert rec["is_ambiguous"] is False

    pos = classify_feedback("Smooth ordering process and quick checkout confirmation")
    assert pos["predicted_theme"] == "positive_experience"
    assert pos["is_ambiguous"] is False

    # Ambiguous, empty, whitespace, short, numeric, punctuation, and out-of-domain inputs
    for bad_text in ["", "   ", None, "ok", "hmm", "12345", "???", "the blue table sits nearby"]:
        amb = classify_feedback(bad_text)
        assert amb["predicted_theme"] == "ambiguous_or_unknown", f"Failed ambiguity check for {bad_text!r}: {amb}"
        assert amb["is_ambiguous"] is True
        assert amb["model_disclosure"] == NLP_MODEL_DISCLOSURE


def test_layered_mobile_phone_prefix_prediction_and_margin_recovery(isolated_client):
    client, _, _ = isolated_client
    csv_data = (
        "session_id,customer_id,customer_name,timestamp,event_type,page,product_name,cart_value,metadata\n"
        "S-MOB,C99,Priya Nair,2026-12-10T10:00:00,search,/search,NovaPhone 5G Pro,0,\"{\"\"query\"\":\"\"5G phone\"\"}\"\n"
        "S-MOB,C99,Priya Nair,2026-12-10T10:00:30,product_compare,/compare,NovaPhone 5G Pro,0,\"{\"\"compared\"\":2}\"\n"
        "S-MOB,C99,Priya Nair,2026-12-10T10:01:00,product_compare,/compare,NovaPhone 5G Pro,0,\"{\"\"compared\"\":2}\"\n"
        "S-MOB,C99,Priya Nair,2026-12-10T10:01:30,add_to_cart,/product,NovaPhone 5G Pro,499,{}\n"
        "S-MOB,C99,Priya Nair,2026-12-10T10:04:00,shipping_info,/checkout/shipping,NovaPhone 5G Pro,499,\"{\"\"shipping_fee\"\":25.0}\"\n"
    ).encode("utf-8")
    assert client.post("/api/data/upload", files={"file": ("mob.csv", csv_data, "text/csv")}).status_code == 200
    assert client.post("/api/analyze").status_code == 200

    detail = client.get("/api/sessions/S-MOB").json()
    fr = detail["friction"]
    assert fr["primary_category"] == "delivery_uncertainty"
    assert len(fr["causal_hypotheses"]) >= 2
    assert fr["causal_hypotheses"][0]["category"] == "delivery_uncertainty"
    assert fr["causal_hypotheses"][1]["category"] == "product_uncertainty"
    assert abs(sum(h["confidence_share_pct"] for h in fr["causal_hypotheses"]) - 100.0) <= 0.2

    traj = fr["prefix_trajectory"]
    assert len(traj) == 5
    assert traj[0]["risk_score"] < traj[4]["risk_score"]
    assert traj[4]["in_session_trigger"] is not None

    rec = detail["recovery"]
    assert rec["estimated_incentive_cost"] == 18.0
    assert rec["estimated_net_margin_protected"] > 0


def test_risk_score_boundaries_and_no_double_counting(isolated_client):
    client, _, _ = isolated_client

    csv_data = (
        "session_id,customer_id,customer_name,timestamp,event_type,page,product_name,cart_value,error_code\n"
        # Normal completed purchase -> low risk
        "S-OK,C10,Aarav,2026-12-10T09:00:00,add_to_cart,/p,Lamp,79,\n"
        "S-OK,C10,Aarav,2026-12-10T09:01:00,checkout_start,/checkout,Lamp,79,\n"
        "S-OK,C10,Aarav,2026-12-10T09:02:00,purchase_complete,/success,Lamp,79,\n"
        # 5 payment failures -> must still cap at repeated failure tier (35 pts) and total <= 100
        "S-RETRY,C11,Liam,2026-12-10T09:00:00,add_to_cart,/p,Hub,200,\n"
        "S-RETRY,C11,Liam,2026-12-10T09:01:00,checkout_start,/checkout,Hub,200,\n"
        "S-RETRY,C11,Liam,2026-12-10T09:02:00,payment_failed,/pay,Hub,200,GATEWAY_TIMEOUT\n"
        "S-RETRY,C11,Liam,2026-12-10T09:03:00,payment_failed,/pay,Hub,200,GATEWAY_TIMEOUT\n"
        "S-RETRY,C11,Liam,2026-12-10T09:04:00,payment_failed,/pay,Hub,200,GATEWAY_TIMEOUT\n"
        "S-RETRY,C11,Liam,2026-12-10T09:05:00,payment_failed,/pay,Hub,200,GATEWAY_TIMEOUT\n"
        "S-RETRY,C11,Liam,2026-12-10T09:06:00,payment_failed,/pay,Hub,200,GATEWAY_TIMEOUT\n"
        "S-RETRY,C11,Liam,2026-12-10T09:07:00,exit_intent,/pay,Hub,200,\n"
    ).encode("utf-8")

    assert client.post("/api/data/upload", files={"file": ("bounds.csv", csv_data, "text/csv")}).status_code == 200
    assert client.post("/api/analyze").status_code == 200

    s_ok = client.get("/api/sessions/S-OK").json()
    assert s_ok["friction"]["risk_score"] == 0
    assert s_ok["friction"]["risk_level"] == "low"
    assert s_ok["purchase_status"] == "completed"

    s_retry = client.get("/api/sessions/S-RETRY").json()
    score = s_retry["friction"]["risk_score"]
    assert 0 <= score <= 100
    pay_factor = next(f for f in s_retry["friction"]["score_breakdown"] if f["factor"] == "Payment Gate Friction")
    assert pay_factor["points"] == 35  # never multiplied by 5 failures


def test_full_demo_workflow_recovery_edit_and_persistence(isolated_client):
    client, db_url, _ = isolated_client

    # 1. Load synthetic demo dataset
    up = client.post("/api/data/upload?demo=true&replace=true")
    assert up.status_code == 200
    up_data = up.json()
    assert up_data["is_synthetic"] is True
    assert up_data["sessions_created_or_updated"] == 150

    # 2. Run analysis
    an = client.post("/api/analyze")
    assert an.status_code == 200
    an_data = an.json()
    assert an_data["sessions_analyzed"] == 150
    assert an_data["friction_detected_count"] == 105  # 150 - 45 normal purchases

    # 3. Dashboard metrics, funnel & systemic fixes
    dash = client.get("/api/dashboard").json()
    assert dash["total_sessions"] == 150
    assert dash["completed_sessions"] == 45
    assert dash["abandoned_sessions"] == 105
    assert dash["synthetic_session_count"] == 150
    assert dash["estimated_cart_value_at_risk"] > 0
    assert dash["estimated_net_margin_protected"] > 0
    assert len(dash["systemic_fixes"]) >= 2
    assert "estimate" in dash["cart_value_at_risk_label"].lower()
    assert len(dash["funnel"]) == 5

    # 4. Friction endpoint
    frictions = client.get("/api/friction?min_score=60").json()
    assert len(frictions) > 0
    assert all(f["risk_score"] >= 60 for f in frictions)

    # 5. Edit recovery draft & verify persistence across fresh SQLAlchemy engine ("restart")
    first_sess = client.get(f"/api/sessions/{frictions[0]['session_id']}").json()
    rec_id = first_sess["recovery"]["id"]
    upd = client.post(
        f"/api/recovery/{rec_id}",
        json={
            "message_subject": "Updated: Instant UPI link for your cart",
            "message_draft": "Hi there, please use this direct backup link to finish checkout.",
            "status": "approved",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["edited_by_user"] is True
    assert upd.json()["status"] == "approved"

    # 6. Reports endpoint (including all 6 NLP feedback themes inferred live)
    rep = client.get("/api/reports").json()
    assert rep["total_sessions"] == 150
    assert rep["recovery_status_counts"]["approved"] == 1
    assert "JourneyPulse AI" in rep["markdown_report"]
    for expected_theme in [
        "payment_issue",
        "delivery_concern",
        "product_confusion",
        "recommendation_mismatch",
        "positive_experience",
        "ambiguous_or_unknown",
    ]:
        assert rep["feedback_theme_counts"].get(expected_theme, 0) > 0, (
            f"Missing NLP theme {expected_theme} in {rep['feedback_theme_counts']}"
        )

    # 7. Simulate app restart with a brand-new engine pointing at the same SQLite file
    fresh_engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    FreshSession = sessionmaker(bind=fresh_engine, future=True)
    with FreshSession() as db:
        from app.models import CustomerSession, RecoveryAction

        assert db.query(CustomerSession).count() == 150
        persisted_rec = db.query(RecoveryAction).filter(RecoveryAction.id == rec_id).first()
        assert persisted_rec is not None
        assert persisted_rec.status == "approved"
        assert persisted_rec.message_subject == "Updated: Instant UPI link for your cart"
    fresh_engine.dispose()


def test_synthetic_generator_shape():
    df = generate_synthetic_journey_df(150)
    assert df["session_id"].nunique() == 150
    assert bool(df["is_synthetic"].all()) is True
