"""Historical payment-failure risk calibration & holdout evaluation pipeline.

Honesty & Validation Policy:
- Does NOT claim production accuracy using synthetic demo data.
- Refuses datasets marked `is_synthetic=true` so synthetic patterns are never
  reported as validated historical conversion metrics.
- Evaluates a transparent Logistic Regression classifier on a stratified/chronological
  holdout split when supplied a real historical labelled CSV.
"""

from typing import Dict
import numpy as np
import pandas as pd

from .ingestion import CSVValidationError, validate_and_parse_csv


class HistoricalEvalError(ValueError):
    """Raised when historical labelled CSV fails validation for ML evaluation."""


def _pure_numpy_binary_logreg(X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray) -> np.ndarray:
    """Standardized L2-regularized binary Logistic Regression using NumPy."""
    mean = X_train.mean(axis=0)
    std = X_train.std(axis=0)
    std[std == 0] = 1.0
    X_tr = (X_train - mean) / std
    X_te = (X_test - mean) / std

    w = np.zeros(X_tr.shape[1], dtype=np.float64)
    b = 0.0
    lr = 0.25
    reg = 0.01
    n = max(1, len(y_train))

    for _ in range(400):
        logits = np.clip(X_tr @ w + b, -30.0, 30.0)
        preds = 1.0 / (1.0 + np.exp(-logits))
        err = (preds - y_train) / n
        w -= lr * (X_tr.T @ err + reg * w)
        b -= lr * float(np.sum(err))

    test_logits = np.clip(X_te @ w + b, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-test_logits))


def evaluate_payment_risk_on_historical_csv(file_bytes: bytes) -> Dict:
    """Train and evaluate a binary payment-failure predictor on non-synthetic historical CSV."""
    try:
        df = validate_and_parse_csv(file_bytes)
    except CSVValidationError as exc:
        raise HistoricalEvalError(str(exc)) from exc

    if "is_synthetic" in df.columns:
        synth_flags = df["is_synthetic"].astype(str).str.strip().str.lower().isin({"true", "1", "yes"})
        if synth_flags.any():
            raise HistoricalEvalError(
                "Refusing to report ML accuracy on synthetic demo data (is_synthetic=true). "
                "Upload a real historical labelled CSV to evaluate model calibration."
            )

    # Sessionize into per-session feature vectors + binary target (had_payment_failure)
    rows = []
    for sid, group in df.groupby("session_id", sort=False):
        group = group.sort_values("parsed_timestamp")
        events = [str(et).strip().lower() for et in group["event_type"].tolist()]
        ts = [t.to_pydatetime() for t in group["parsed_timestamp"]]
        gaps = [(ts[i] - ts[i - 1]).total_seconds() for i in range(1, len(ts))]
        rows.append(
            {
                "session_id": sid,
                "started_at": ts[0],
                "event_count": len(events),
                "checkout_attempts": sum(1 for e in events if e in {"checkout_start", "payment_attempt"}),
                "compare_count": sum(1 for e in events if e == "product_compare"),
                "faq_count": sum(1 for e in events if e == "faq_delivery_check"),
                "max_gap": max(gaps) if gaps else 0.0,
                "cart_value": float(group["cart_value"].max()),
                "target": 1 if any(e == "payment_failed" for e in events) else 0,
            }
        )

    sess_df = pd.DataFrame(rows).sort_values("started_at").reset_index(drop=True)
    if len(sess_df) < 20:
        raise HistoricalEvalError(
            f"Need at least 20 historical sessions for holdout validation (found {len(sess_df)})."
        )

    positives = int(sess_df["target"].sum())
    negatives = len(sess_df) - positives
    if positives < 4 or negatives < 4:
        raise HistoricalEvalError(
            "Historical dataset needs at least 4 positive (payment_failed) and 4 negative sessions."
        )

    split_idx = int(len(sess_df) * 0.75)
    train_df = sess_df.iloc[:split_idx]
    test_df = sess_df.iloc[split_idx:]
    if train_df["target"].nunique() < 2 or test_df["target"].nunique() < 2:
        raise HistoricalEvalError(
            "Chronological 75/25 split lacks both classes in train or test slice; provide a larger balanced dataset."
        )

    feat_cols = ["event_count", "checkout_attempts", "compare_count", "faq_count", "max_gap", "cart_value"]
    X_train = train_df[feat_cols].to_numpy(dtype=np.float64)
    y_train = train_df["target"].to_numpy(dtype=np.float64)
    X_test = test_df[feat_cols].to_numpy(dtype=np.float64)
    y_test = test_df["target"].to_numpy(dtype=np.int64)

    probs = _pure_numpy_binary_logreg(X_train, y_train, X_test)
    preds = (probs >= 0.5).astype(np.int64)

    tp = int(np.sum((preds == 1) & (y_test == 1)))
    tn = int(np.sum((preds == 0) & (y_test == 0)))
    fp = int(np.sum((preds == 1) & (y_test == 0)))
    fn = int(np.sum((preds == 0) & (y_test == 1)))

    total = len(y_test)
    accuracy = round((tp + tn) / total, 4) if total else 0.0
    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0

    return {
        "sessions_total": len(sess_df),
        "train_sessions": len(train_df),
        "holdout_sessions": len(test_df),
        "positive_rate_test": round(float(np.mean(y_test)), 4),
        "holdout_accuracy": accuracy,
        "holdout_precision": precision,
        "holdout_recall": recall,
        "holdout_f1": f1,
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "disclosure": (
            "Measured on chronological 75/25 holdout split of the uploaded non-synthetic historical CSV."
        ),
    }
