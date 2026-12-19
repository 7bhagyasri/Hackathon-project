"""JourneyPulse AI 2.0 tests: event ingestion, activity feed, simulator, security, and audit."""

from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.auth import hash_password, issue_session_token, verify_password, verify_session_token  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.nlp_engine import classify_feedback, evaluate_feedback_classifier  # noqa: E402
from app.security import MAX_EVENT_BATCH_SIZE, mask_email, mask_name, sanitize_metadata  # noqa: E402
from app.simulator_engine import compare_recovery_scenarios  # noqa: E402


@pytest.fixture()
def isolated_client(tmp_path):
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_journeypulse_v2.db"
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
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def test_event_ingestion_idempotency_and_validation(isolated_client):
    client = isolated_client

    # Single valid event with non-UTC timezone offset (normalized to UTC)
    single_resp = client.post(
        "/api/events",
        json={
            "event_uid": "EVT-1001",
            "session_key": "API-SESS-1",
            "customer_id": "CUST-ANON-1",
            "timestamp": "2026-12-19T15:30:00+05:30",  # equals 10:00:00Z
            "event_type": "add_to_cart",
            "page": "/product",
            "cart_value": 199.5,
            "metadata": {"card_number": "4111-1111", "query": "5G phone"},
        },
    )
    assert single_resp.status_code == 200
    body = single_resp.json()
    assert body["inserted"] == 1
    assert body["skipped_duplicates"] == 0
    assert body["rejected"] == 0

    # Duplicate event_uid must be skipped idempotently
    dup_resp = client.post(
        "/api/events",
        json={
            "event_uid": "EVT-1001",
            "session_key": "API-SESS-1",
            "customer_id": "CUST-ANON-1",
            "timestamp": "2026-12-19T10:00:00Z",
            "event_type": "add_to_cart",
            "page": "/product",
            "cart_value": 199.5,
        },
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["inserted"] == 0
    assert dup_resp.json()["skipped_duplicates"] == 1

    # Batch mixing valid, duplicate, naive timestamp (rejected), and unsupported event type (rejected)
    batch_resp = client.post(
        "/api/events",
        json={
            "batch_name": "mixed_test_batch",
            "events": [
                {
                    "event_uid": "EVT-1002",
                    "session_key": "API-SESS-1",
                    "customer_id": "CUST-ANON-1",
                    "timestamp": "2026-12-19T10:05:00Z",
                    "event_type": "payment_failed",
                    "page": "/checkout/payment",
                    "cart_value": 199.5,
                    "error_code": "GATEWAY_TIMEOUT",
                },
                {
                    "event_uid": "EVT-1002",
                    "session_key": "API-SESS-1",
                    "customer_id": "CUST-ANON-1",
                    "timestamp": "2026-12-19T10:05:00Z",
                    "event_type": "payment_failed",
                    "page": "/checkout/payment",
                    "cart_value": 199.5,
                },
                {
                    "event_uid": "EVT-BAD-TS",
                    "session_key": "API-SESS-1",
                    "customer_id": "CUST-ANON-1",
                    "timestamp": "2026-12-19T10:06:00",  # missing timezone
                    "event_type": "exit_intent",
                    "page": "/checkout/payment",
                    "cart_value": 199.5,
                },
                {
                    "event_uid": "EVT-BAD-TYPE",
                    "session_key": "API-SESS-1",
                    "customer_id": "CUST-ANON-1",
                    "timestamp": "2026-12-19T10:07:00Z",
                    "event_type": "unknown_madeup_event",
                    "page": "/checkout/payment",
                    "cart_value": 199.5,
                },
            ],
        },
    )
    assert batch_resp.status_code == 200
    bdata = batch_resp.json()
    assert bdata["inserted"] == 1
    assert bdata["skipped_duplicates"] == 1
    assert bdata["rejected"] == 2

    # Negative cart_value rejected by Pydantic validation
    neg_resp = client.post(
        "/api/events",
        json={
            "event_uid": "EVT-NEG",
            "session_key": "API-SESS-1",
            "customer_id": "CUST-ANON-1",
            "timestamp": "2026-12-19T10:08:00Z",
            "event_type": "add_to_cart",
            "cart_value": -10.0,
        },
    )
    assert neg_resp.status_code == 422

    # Confirm sensitive metadata key stripped and timezone normalized to UTC
    detail = client.get("/api/sessions/API-SESS-1").json()
    ev1 = next(e for e in detail["events"] if e["event_uid"] == "EVT-1001")
    assert ev1["timestamp"].startswith("2026-12-19T10:00:00")
    assert "card_number" not in ev1["metadata"]
    assert ev1["metadata"]["query"] == "5G phone"


def test_event_batch_size_limit(isolated_client):
    client = isolated_client
    oversized = [
        {
            "event_uid": f"EVT-OV-{i}",
            "session_key": "S-OV",
            "customer_id": "C-OV",
            "timestamp": "2026-12-19T10:00:00Z",
            "event_type": "page_view",
        }
        for i in range(MAX_EVENT_BATCH_SIZE + 1)
    ]
    resp = client.post("/api/events", json={"batch_name": "too_big", "events": oversized})
    assert resp.status_code == 400
    assert "exceeds maximum" in resp.json()["detail"].lower()


def test_recent_events_feed_empty_filters_and_limits(isolated_client):
    client = isolated_client

    empty = client.get("/api/events/recent").json()
    assert empty["count"] == 0
    assert empty["events"] == []
    assert "polling" in empty["polling_note"].lower()

    client.post(
        "/api/events",
        json={
            "events": [
                {
                    "event_uid": "FEED-1",
                    "session_key": "S-FEED",
                    "customer_id": "C-FEED",
                    "timestamp": "2026-12-19T09:00:00Z",
                    "event_type": "page_view",
                    "page": "/home",
                },
                {
                    "event_uid": "FEED-2",
                    "session_key": "S-FEED",
                    "customer_id": "C-FEED",
                    "timestamp": "2026-12-19T09:05:00Z",
                    "event_type": "payment_failed",
                    "page": "/checkout/payment",
                    "error_code": "UPI_AUTH_FAILED",
                },
            ]
        },
    )

    feed_all = client.get("/api/events/recent?limit=1").json()
    assert feed_all["count"] == 1
    assert feed_all["events"][0]["event_uid"] == "FEED-2"

    feed_since = client.get("/api/events/recent?since=2026-12-19T09:01:00Z").json()
    assert feed_since["count"] == 1
    assert feed_since["events"][0]["event_uid"] == "FEED-2"

    feed_type = client.get("/api/events/recent?event_type=page_view").json()
    assert feed_type["count"] == 1
    assert feed_type["events"][0]["event_uid"] == "FEED-1"

    bad_limit = client.get("/api/events/recent?limit=500")
    assert bad_limit.status_code == 422


def test_simulator_formula_and_edge_cases(isolated_client):
    # Deterministic formula check
    res = compare_recovery_scenarios(
        session_count=100,
        total_cart_value=20000.0,
        gross_margin_rate=0.40,
        baseline_conversion_rate=0.10,
        interventions=[
            {
                "key": "custom_test",
                "cost_per_session": 1.0,
                "discount_rate": 0.10,
                "response_low": 0.05,
                "response_mid": 0.10,
                "response_high": 0.20,
            }
        ],
    )
    mid = res["scenarios"][0]["mid"]
    assert mid["expected_incremental_orders"] == 10.0
    assert mid["expected_gross_value"] == 2000.0
    assert mid["expected_gross_margin"] == 800.0
    assert mid["incentive_and_ops_cost"] == 300.0  # (100 * 1.0) + (2000 * 0.10)
    assert mid["estimated_net_value"] == 500.0
    assert "not measured uplift" in res["disclosure"].lower()

    # Zero sessions edge case
    zero = compare_recovery_scenarios(0, 0.0, 0.35, 0.05, [{"key": "payment_retry_assist"}])
    assert zero["scenarios"][0]["mid"]["estimated_net_value"] == 0.0

    # Invalid range rejection
    with pytest.raises(ValueError):
        compare_recovery_scenarios(
            10, 1000.0, 0.35, 0.05,
            [{"key": "bad", "response_low": 0.3, "response_mid": 0.2, "response_high": 0.4}],
        )

    # API endpoint check
    api_resp = isolated_client.post(
        "/api/simulator/compare",
        json={
            "session_count": 20,
            "total_cart_value": 4000.0,
            "gross_margin_rate": 0.35,
            "baseline_conversion_rate": 0.05,
        },
    )
    assert api_resp.status_code == 200
    assert len(api_resp.json()["scenarios"]) >= 5


def test_audit_trail_sample_csv_and_system_status(isolated_client):
    client = isolated_client

    csv_resp = client.get("/api/data/sample-csv")
    assert csv_resp.status_code == 200
    assert "customer_id" in csv_resp.text and "timestamp" in csv_resp.text and "event_type" in csv_resp.text

    up = client.post("/api/data/upload?demo=true&replace=true")
    assert up.status_code == 200
    assert client.post("/api/analyze").status_code == 200

    frictions = client.get("/api/friction?min_score=60").json()
    sess = client.get(f"/api/sessions/{frictions[0]['session_id']}").json()
    rec_id = sess["recovery"]["id"]
    upd = client.post(
        f"/api/recovery/{rec_id}",
        json={"status": "approved"},
        headers={"X-Actor-Id": "test-reviewer"},
    )
    assert upd.status_code == 200

    audit = client.get("/api/audit").json()
    assert len(audit) >= 1
    assert audit[0]["actor_id"] == "test-reviewer"
    assert audit[0]["new_status"] == "approved"

    sys_resp = client.get("/api/system/status")
    assert sys_resp.status_code == 200
    sys_data = sys_resp.json()
    assert sys_data["version"] == "2.0.0"
    assert sys_data["config"]["external_email_dispatch_enabled"] is False
    assert sys_data["counts"]["sessions"] == 150
    assert len(sys_data["recent_batches"]) >= 1


def test_security_and_auth_helpers():
    cleaned = sanitize_metadata({"password": "secret", "cvv": "123", "pin": "4321", "shipping_fee": 15.0})
    assert "password" not in cleaned
    assert "cvv" not in cleaned
    assert "pin" not in cleaned
    assert cleaned["shipping_fee"] == 15.0

    assert mask_email("maya.patel@example-synthetic.test") == "ma***@example-synthetic.test"
    assert mask_email(None) is None
    assert mask_name("Maya Patel") == "Ma*** Pa***"
    assert mask_name("Anonymized Customer") == "Anonymized Customer"
    assert mask_name(None) is None

    pw_hash = hash_password("strong-pass-123", iterations=10_000)
    assert verify_password("strong-pass-123", pw_hash) is True
    assert verify_password("wrong-pass-123", pw_hash) is False

    tok = issue_session_token("ops_admin", "admin")
    claims = verify_session_token(tok)
    assert claims is not None
    assert claims["sub"] == "ops_admin"
    assert claims["role"] == "admin"


def test_telugu_english_nlp_and_assistant_and_consent(isolated_client):
    client = isolated_client

    # Telugu + Tenglish demo classification
    te_pay = classify_feedback("పేమెంట్ ఫెయిల్ అయింది UPI పనిచేయడం లేదు")
    assert te_pay["predicted_theme"] == "payment_issue"
    assert te_pay["language"] in {"te", "te_en_mixed"}

    teng_deliv = classify_feedback("Delivery eppudu vastundi shipping fee chala ekkuva")
    assert teng_deliv["predicted_theme"] == "delivery_concern"
    assert teng_deliv["language"] == "tenglish"

    eval_resp = client.get("/api/nlp/evaluation")
    assert eval_resp.status_code == 200
    eval_data = eval_resp.json()
    assert eval_data["english_eval"]["sample_count"] == 10
    assert eval_data["telugu_eval"]["sample_count"] == 10
    assert "not production" in eval_data["disclosure"].lower()

    # Load demo & test grounded assistant with session context
    assert client.post("/api/data/upload?demo=true&replace=true").status_code == 200
    assert client.post("/api/analyze").status_code == 200
    frictions = client.get("/api/friction?category=payment_friction").json()
    pay_sess_id = frictions[0]["session_id"]

    ast_resp = client.post(
        "/api/assistant/respond",
        json={"message": "Why did my payment fail?", "session_id": pay_sess_id},
    )
    assert ast_resp.status_code == 200
    ast_data = ast_resp.json()
    assert ast_data["intent"] == "payment_help"
    assert len(ast_data["grounded_facts"]) >= 1

    # Consent enforcement before marking recovery action as 'sent'
    sess_detail = client.get(f"/api/sessions/{pay_sess_id}").json()
    rec_id = sess_detail["recovery"]["id"]
    no_consent = client.post(f"/api/recovery/{rec_id}", json={"status": "sent"})
    assert no_consent.status_code == 400
    with_consent = client.post(
        f"/api/recovery/{rec_id}",
        json={"status": "sent", "customer_consent_verified": True, "delivery_channel": "sms"},
    )
    assert with_consent.status_code == 200
    assert with_consent.json()["status"] == "sent"
    assert with_consent.json()["delivery_channel"] == "sms"
    assert with_consent.json()["customer_consent_verified"] is True


def test_rbac_bootstrap_login_and_privacy_masking(isolated_client):
    client = isolated_client

    # Load demo in local_demo_no_auth before bootstrapping first admin
    assert client.post("/api/data/upload?demo=true&replace=true").status_code == 200

    # Bootstrap initial admin (zero hardcoded passwords)
    boot = client.post(
        "/api/auth/bootstrap",
        json={"username": "root_admin", "password": "AdminPassword123"},
    )
    assert boot.status_code == 201
    admin_token = boot.json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    # Unauthenticated read & mutation routes must be rejected once accounts exist (401)
    assert client.post("/api/analyze").status_code == 401
    assert client.get("/api/sessions").status_code == 401
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/audit").status_code == 401

    # Create a viewer user (read-only role)
    viewer_create = client.post(
        "/api/admin/users",
        json={"username": "audit_viewer", "password": "ViewerPassword123", "role": "viewer"},
        headers=admin_hdr,
    )
    assert viewer_create.status_code == 201

    viewer_login = client.post(
        "/api/auth/login",
        json={"username": "audit_viewer", "password": "ViewerPassword123"},
    )
    assert viewer_login.status_code == 200
    viewer_hdr = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}

    # Viewer can read dashboard & sessions (with masked emails) but cannot run analysis or mask PII
    assert client.get("/api/dashboard", headers=viewer_hdr).status_code == 200
    assert client.post("/api/analyze", headers=viewer_hdr).status_code == 403
    assert client.post("/api/admin/privacy/mask-pii", headers=viewer_hdr).status_code == 403

    # Admin can mask PII across all sessions
    mask_resp = client.post("/api/admin/privacy/mask-pii", headers=admin_hdr)
    assert mask_resp.status_code == 200
    assert mask_resp.json()["sessions_masked"] == 150
    sessions = client.get("/api/sessions", headers=admin_hdr).json()
    assert sessions[0]["customer_name"] == "Anonymized Customer"
    assert "***@" in sessions[0]["customer_email"]


def test_dispatch_safeguards_suppression_and_historical_payment_ml(isolated_client):
    client = isolated_client
    assert client.post("/api/data/upload?demo=true&replace=true").status_code == 200
    assert client.post("/api/analyze").status_code == 200

    frictions = client.get("/api/friction?category=payment_friction").json()
    sess_id = frictions[0]["session_id"]
    sess = client.get(f"/api/sessions/{sess_id}").json()
    rec_id = sess["recovery"]["id"]
    assert "***@" in sess["recovery"]["customer_email"]
    assert "***" in (sess["customer_name"] or "***")

    # 1. Dispatch blocked when draft is not approved
    d1 = client.post(f"/api/recovery/{rec_id}/dispatch", json={})
    assert d1.status_code == 400
    assert "approved" in d1.json()["detail"].lower()

    # 2. Approve with verified consent, add suppression entry -> blocked by suppression
    assert client.post(
        f"/api/recovery/{rec_id}",
        json={"status": "approved", "customer_consent_verified": True, "delivery_channel": "email"},
    ).status_code == 200
    assert client.post(
        "/api/admin/suppression",
        json={"identifier": sess["customer_id"], "channel": "email", "reason": "opt_out"},
    ).status_code == 201

    d2 = client.post(f"/api/recovery/{rec_id}/dispatch", json={})
    assert d2.status_code == 400
    assert "suppression" in d2.json()["detail"].lower()

    # 3. On a non-suppressed approved session, dispatch refuses honestly when SMTP is unconfigured
    sess2 = client.get(f"/api/sessions/{frictions[1]['session_id']}").json()
    rec2_id = sess2["recovery"]["id"]
    assert client.post(
        f"/api/recovery/{rec2_id}",
        json={"status": "approved", "customer_consent_verified": True, "delivery_channel": "email"},
    ).status_code == 200
    d3 = client.post(f"/api/recovery/{rec2_id}/dispatch", json={})
    assert d3.status_code == 400
    assert "not configured" in d3.json()["detail"].lower()

    # 4. Payment ML evaluation refuses synthetic CSV
    synth_csv = (
        "session_id,customer_id,timestamp,event_type,cart_value,is_synthetic\n"
        "S1,C1,2026-12-01T10:00:00Z,add_to_cart,100,true\n"
    ).encode("utf-8")
    r_synth = client.post(
        "/api/ml/evaluate-payment-model",
        files={"file": ("synth.csv", synth_csv, "text/csv")},
    )
    assert r_synth.status_code == 400
    assert "synthetic" in r_synth.json()["detail"].lower()

    # 5. Payment ML evaluation succeeds on real non-synthetic historical CSV (24 sessions)
    lines = ["session_id,customer_id,timestamp,event_type,cart_value,is_synthetic"]
    for i in range(1, 25):
        day = f"{i:02d}"
        lines.append(f"H-{i},C-{i},2026-11-{day}T09:00:00Z,add_to_cart,{50 + i * 5},false")
        lines.append(f"H-{i},C-{i},2026-11-{day}T09:01:00Z,checkout_start,{50 + i * 5},false")
        if i % 2 == 0:
            lines.append(f"H-{i},C-{i},2026-11-{day}T09:02:00Z,payment_failed,{50 + i * 5},false")
        else:
            lines.append(f"H-{i},C-{i},2026-11-{day}T09:02:00Z,purchase_complete,{50 + i * 5},false")
    hist_csv = "\n".join(lines).encode("utf-8")
    r_hist = client.post(
        "/api/ml/evaluate-payment-model",
        files={"file": ("hist.csv", hist_csv, "text/csv")},
    )
    assert r_hist.status_code == 200
    hdata = r_hist.json()
    assert hdata["sessions_total"] == 24
    assert 0.0 <= hdata["holdout_accuracy"] <= 1.0


def test_qa_error_states_filters_append_and_assistant_variants(isolated_client, monkeypatch):
    client = isolated_client

    # Empty DB analysis -> 400
    assert client.post("/api/analyze").status_code == 400
    # Missing session & recovery -> 404
    assert client.get("/api/sessions/999999").status_code == 404
    assert client.post("/api/recovery/999999", json={"status": "approved"}).status_code == 404

    # Upload size limit enforcement
    from app import security as sec_mod
    monkeypatch.setattr(sec_mod, "MAX_UPLOAD_BYTES", 32)
    oversized_csv = b"customer_id,timestamp,event_type\nC1,2026-12-19T10:00:00Z,page_view\n"
    up_big = client.post(
        "/api/data/upload",
        files={"file": ("big.csv", oversized_csv, "text/csv")},
    )
    assert up_big.status_code == 400
    assert "exceeds maximum" in up_big.json()["detail"].lower()
    monkeypatch.undo()

    # Append mode (?replace=false) preserves prior sessions
    csv1 = b"session_id,customer_id,timestamp,event_type,cart_value\nS-A1,C-A1,2026-12-19T10:00:00Z,add_to_cart,100\n"
    csv2 = b"session_id,customer_id,timestamp,event_type,cart_value\nS-A2,C-A2,2026-12-19T11:00:00Z,purchase_complete,200\n"
    assert client.post("/api/data/upload?replace=true", files={"file": ("a1.csv", csv1, "text/csv")}).status_code == 200
    assert client.post("/api/data/upload?replace=false", files={"file": ("a2.csv", csv2, "text/csv")}).status_code == 200
    assert client.post("/api/analyze").status_code == 200

    all_sess = client.get("/api/sessions").json()
    assert len(all_sess) == 2
    assert len(client.get("/api/sessions?status=completed").json()) == 1
    assert len(client.get("/api/sessions?search=S-A1").json()) == 1

    # Invalid recovery workflow status -> 422
    s_a1 = client.get("/api/sessions/S-A1").json()
    rec_id = s_a1["recovery"]["id"]
    assert client.post(f"/api/recovery/{rec_id}", json={"status": "not_a_real_status"}).status_code == 422

    # Simulator session_id & category cohorts + 404 check
    assert client.post("/api/simulator/compare", json={"session_id": 999999}).status_code == 404
    sim_sess = client.post("/api/simulator/compare", json={"session_id": s_a1["id"]})
    assert sim_sess.status_code == 200
    assert sim_sess.json()["cohort"]["session_count"] == 1
    sim_cat = client.post("/api/simulator/compare", json={"friction_category": "checkout_abandonment"})
    assert sim_cat.status_code == 200

    # Assistant intents & validation
    assert client.post("/api/assistant/respond", json={"message": "   "}).status_code == 400
    assert client.post("/api/assistant/respond", json={"message": "hi", "session_id": 999999}).status_code == 404
    deliv_ans = client.post("/api/assistant/respond", json={"message": "When will my order ship?"})
    assert deliv_ans.status_code == 200
    assert deliv_ans.json()["intent"] == "delivery_info"
    prod_ans = client.post("/api/assistant/respond", json={"message": "Compare laptop specs and warranty"})
    assert prod_ans.status_code == 200
    assert prod_ans.json()["intent"] == "product_faq"
