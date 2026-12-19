"""Lightweight TF-IDF + Logistic Regression NLP feedback theme classifier (English + Telugu/Tenglish demo).

Uses scikit-learn when available and permitted by OS Application Control;
falls back to an equivalent pure-Python + NumPy TF-IDF (1-2 ngrams) +
L2-regularized Multinomial Logistic Regression model when compiled sklearn
DLLs are blocked by Windows Application Control.

Important Disclosure:
- This is a small demonstration classifier trained on curated English and
  Telugu/Romanized-Telugu examples, NOT a production-validated model.
- Evaluation metrics returned by `evaluate_feedback_classifier()` are measured
  solely on a small separate held-out demonstration fixture.
"""

from collections import Counter
from functools import lru_cache
import math
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    SKLEARN_AVAILABLE = True
except (ImportError, OSError):
    SKLEARN_AVAILABLE = False

BASE_DISCLOSURE = (
    "Demonstration TF-IDF + Logistic Regression model trained on a small curated "
    "English + Telugu/Tenglish sample dataset (not production-validated)."
)

NLP_MODEL_DISCLOSURE = (
    BASE_DISCLOSURE
    if SKLEARN_AVAILABLE
    else f"{BASE_DISCLOSURE} [NumPy pure-Python TF-IDF+LogReg runtime used because OS Application Control blocked scikit-learn DLLs]"
)

ENGLISH_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "had", "has", "have", "i", "if", "in", "is", "it", "my", "of", "on",
    "or", "our", "so", "that", "the", "this", "to", "was", "were", "with",
}

TOKEN_REGEX = re.compile(r"[a-z0-9\u0c00-\u0c7f]{2,}")
MEANINGFUL_TOKEN_REGEX = re.compile(r"[A-Za-z\u0C00-\u0C7F]{2,}")
TELUGU_SCRIPT_REGEX = re.compile(r"[\u0C00-\u0C7F]")
TENGLISH_HINTS = {
    "avvaledu", "kaledu", "radhu", "ledu", "ekkuva", "chala", "cheppaledu",
    "teliyadu", "ardham", "bagundi", "thondaraga", "dabbulu", "pampandi",
    "eppudu", "vastundi", "sarigga", "kavali", "undhi", "undi",
}

DEMO_TRAINING_DATA: List[Tuple[str, str]] = [
    # --- payment_issue (English) ---
    ("My card failed 3D Secure verification twice and timed out", "payment_issue"),
    ("UPI payment got stuck on the confirmation screen", "payment_issue"),
    ("Checkout gateway froze after clicking pay now", "payment_issue"),
    ("Payment kept declining even though my card has balance", "payment_issue"),
    ("Credit card error and transaction timeout during checkout", "payment_issue"),
    ("Pay button spun forever and charged error code", "payment_issue"),
    ("OTP authentication failed at payment step", "payment_issue"),
    ("Could not complete billing because wallet declined", "payment_issue"),
    # --- payment_issue (Telugu + Tenglish demo) ---
    ("పేమెంట్ ఫెయిల్ అయింది కార్డ్ మరియు UPI పనిచేయడం లేదు", "payment_issue"),
    ("చెక్అవుట్ దగ్గర OTP రాలేదు పేమెంట్ టైమ్ అవుట్ అయింది", "payment_issue"),
    ("UPI payment avvaledu gateway error vastundi", "payment_issue"),
    ("Card decline ayindi payment step stuck ayindi", "payment_issue"),
    # --- delivery_concern (English) ---
    ("Could not tell if express delivery arrives before Friday", "delivery_concern"),
    ("Shipping fees jumped too high on the last checkout step", "delivery_concern"),
    ("Estimated delivery window is vague for my pin code", "delivery_concern"),
    ("No clear return pickup or delivery date guarantee", "delivery_concern"),
    ("Shipping cost and dispatch timeline were unclear", "delivery_concern"),
    ("Too slow delivery estimate and expensive courier charges", "delivery_concern"),
    ("When will my order ship and what is the return policy", "delivery_concern"),
    ("Unexpected delivery charge appeared right before payment", "delivery_concern"),
    ("Parcel dispatch timeline and courier pickup SLA were missing", "delivery_concern"),
    ("Delivery tracking and return pickup window were not shown", "delivery_concern"),
    # --- delivery_concern (Telugu + Tenglish demo) ---
    ("డెలివరీ ఎప్పుడు వస్తుందో తెలియదు షిప్పింగ్ ఛార్జ్ చాలా ఎక్కువగా ఉంది", "delivery_concern"),
    ("ఆర్డర్ రిటర్న్ పాలసీ మరియు డెలివరీ తేదీ స్పష్టంగా లేదు", "delivery_concern"),
    ("Delivery eppudu vastundi shipping fee chala ekkuva undi", "delivery_concern"),
    ("Pin code delivery date sarigga cheppaledu", "delivery_concern"),
    # --- product_confusion (English) ---
    ("Unsure whether the Pro or Standard model fits my laptop", "product_confusion"),
    ("Specs table did not clarify compatibility or dimensions", "product_confusion"),
    ("Too many similar variants and confusing comparison details", "product_confusion"),
    ("Missing battery life and warranty clarity on product page", "product_confusion"),
    ("Sizing chart is confusing and product differences are unclear", "product_confusion"),
    ("Not sure which version works with MacBook USB-C", "product_confusion"),
    ("Confused between two models and removed from cart", "product_confusion"),
    ("Need clearer technical specifications before buying", "product_confusion"),
    # --- product_confusion (Telugu + Tenglish demo) ---
    ("ఈ ప్రొడక్ట్ స్పెసిఫికేషన్స్ మరియు వారంటీ వివరాలు అర్థం కాలేదు", "product_confusion"),
    ("రెండు మోడల్స్ మధ్య తేడా మరియు సైజ్ స్పష్టంగా లేదు", "product_confusion"),
    ("Product specs warranty ardham kaledu clarity ledu", "product_confusion"),
    ("Laptop compatibility sizing details teliyadu confused", "product_confusion"),
    # --- recommendation_mismatch (English) ---
    ("Recommended products did not match what I searched for", "recommendation_mismatch"),
    ("Suggested alternatives were irrelevant and way over budget", "recommendation_mismatch"),
    ("Search recommendations showed unrelated accessories instead of 5G phones", "recommendation_mismatch"),
    ("Poor recommendations carousel kept showing wrong items", "recommendation_mismatch"),
    ("None of the suggested products fit my search criteria", "recommendation_mismatch"),
    ("Irrelevant upsell suggestions made browsing frustrating", "recommendation_mismatch"),
    # --- recommendation_mismatch (Telugu + Tenglish demo) ---
    ("నేను వెతికిన ప్రొడక్ట్ బదులు సంబంధం లేని ఐటమ్స్ చూపించారు", "recommendation_mismatch"),
    ("సెర్చ్ రికమెండేషన్స్ నా బడ్జెట్ కు సరిపోలేదు", "recommendation_mismatch"),
    ("Search recommendations sarigga levu unrelated items chupinchayi", "recommendation_mismatch"),
    ("Suggested items budget ekkuva match avvaledu", "recommendation_mismatch"),
    # --- positive_experience (English) ---
    ("Quick and smooth checkout experience", "positive_experience"),
    ("Easy to find specs and shipping arrived on time", "positive_experience"),
    ("Great purchase flow and fast confirmation", "positive_experience"),
    ("Everything worked smoothly from cart to payment", "positive_experience"),
    ("Loved how clear the delivery date and pricing were", "positive_experience"),
    ("Seamless ordering process with instant receipt", "positive_experience"),
    # --- positive_experience (Telugu + Tenglish demo) ---
    ("చాలా సులభంగా ఆర్డర్ పూర్తి అయింది డెలివరీ సమయానికి వచ్చింది", "positive_experience"),
    ("పేమెంట్ మరియు చెక్అవుట్ ప్రక్రియ చాలా బాగుంది", "positive_experience"),
    ("Checkout chala bagundi order thondaraga complete ayindi", "positive_experience"),
    ("Delivery date pricing clear ga undi smooth experience", "positive_experience"),
]

# Separate held-out demonstration evaluation fixtures (never present in DEMO_TRAINING_DATA)
DEMO_EVAL_DATA_EN: List[Tuple[str, str]] = [
    ("UPI transaction timed out with bank error at payment step", "payment_issue"),
    ("Card declined after 3DS authentication failure", "payment_issue"),
    ("Courier shipping fee jumped right before final checkout", "delivery_concern"),
    ("Delivery timeline for my pin code is missing", "delivery_concern"),
    ("Unclear technical specifications and battery warranty details", "product_confusion"),
    ("Comparison between Pro and Lite models is confusing", "product_confusion"),
    ("Recommended carousel items were unrelated to my search", "recommendation_mismatch"),
    ("Upsell suggestions were over budget and irrelevant", "recommendation_mismatch"),
    ("Fast checkout flow and clear pricing confirmation", "positive_experience"),
    ("Smooth ordering experience with timely delivery", "positive_experience"),
]

DEMO_EVAL_DATA_TE: List[Tuple[str, str]] = [
    ("నా UPI పేమెంట్ ఫెయిల్ అయింది OTP రాలేదు", "payment_issue"),
    ("Card payment gateway error vastundi checkout kaledu", "payment_issue"),
    ("షిప్పింగ్ ఛార్జ్ ఎక్కువగా ఉంది డెలివరీ తేదీ స్పష్టంగా లేదు", "delivery_concern"),
    ("Order delivery eppudu vastundi shipping cost ekkuva", "delivery_concern"),
    ("ప్రొడక్ట్ వారంటీ మరియు స్పెసిఫికేషన్స్ అర్థం కాలేదు", "product_confusion"),
    ("Model compatibility clarity ledu specs ardham kaledu", "product_confusion"),
    ("సెర్చ్ లో చూపించిన రికమెండేషన్స్ నాకు సరిపోలేదు", "recommendation_mismatch"),
    ("Recommended items search ki match avvaledu", "recommendation_mismatch"),
    ("చెక్అవుట్ చాలా బాగుంది ఆర్డర్ సులభంగా పూర్తయింది", "positive_experience"),
    ("Order flow chala bagundi smooth ga complete ayindi", "positive_experience"),
]

CONFIDENCE_THRESHOLD = 0.36
MIN_MARGIN_THRESHOLD = 0.06


def detect_feedback_language(text: str) -> str:
    """Detect whether text is English, Telugu script, or Tenglish/mixed."""
    if TELUGU_SCRIPT_REGEX.search(text):
        has_latin = bool(re.search(r"[A-Za-z]{2,}", text))
        return "te_en_mixed" if has_latin else "te"
    lower_tokens = set(re.findall(r"[a-z]+", text.lower()))
    if lower_tokens & TENGLISH_HINTS:
        return "tenglish"
    return "en"


class PureNumpyTfidfLogistic:
    """Pure-Python + NumPy TF-IDF (1-2 ngrams) + Multinomial Logistic Regression."""

    def __init__(self, lr: float = 1.8, reg: float = 0.0025, epochs: int = 550):
        self.lr = lr
        self.reg = reg
        self.epochs = epochs
        self.vocab: Dict[str, int] = {}
        self.idf: np.ndarray = np.array([])
        self.classes_: List[str] = []
        self.weights: np.ndarray = np.array([])
        self.bias: np.ndarray = np.array([])

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        tokens = [t for t in TOKEN_REGEX.findall(text.lower()) if t not in ENGLISH_STOP_WORDS]
        ngrams = list(tokens)
        for i in range(len(tokens) - 1):
            ngrams.append(f"{tokens[i]} {tokens[i + 1]}")
        return ngrams

    def _transform(self, texts: List[str]) -> np.ndarray:
        X = np.zeros((len(texts), len(self.vocab)), dtype=np.float64)
        for row_idx, txt in enumerate(texts):
            counts = Counter(self._tokenize(txt))
            for term, cnt in counts.items():
                col_idx = self.vocab.get(term)
                if col_idx is not None:
                    X[row_idx, col_idx] = (1.0 + math.log(cnt)) * self.idf[col_idx]
            norm = np.linalg.norm(X[row_idx])
            if norm > 0:
                X[row_idx] /= norm
        return X

    @staticmethod
    def _softmax(logits: np.ndarray) -> np.ndarray:
        shifted = logits - np.max(logits, axis=1, keepdims=True)
        exps = np.exp(shifted)
        return exps / np.sum(exps, axis=1, keepdims=True)

    def fit(self, texts: List[str], labels: List[str]) -> "PureNumpyTfidfLogistic":
        doc_tokens = [self._tokenize(t) for t in texts]
        df_counts: Counter = Counter()
        for toks in doc_tokens:
            for term in set(toks):
                df_counts[term] += 1

        terms = sorted(df_counts.keys())
        self.vocab = {term: i for i, term in enumerate(terms)}
        n_docs = len(texts)
        self.idf = np.array(
            [math.log((1.0 + n_docs) / (1.0 + df_counts[t])) + 1.0 for t in terms],
            dtype=np.float64,
        )

        X = self._transform(texts)
        self.classes_ = sorted(set(labels))
        class_to_idx = {c: i for i, c in enumerate(self.classes_)}
        Y = np.zeros((n_docs, len(self.classes_)), dtype=np.float64)
        for i, lbl in enumerate(labels):
            Y[i, class_to_idx[lbl]] = 1.0

        n_features = X.shape[1]
        n_classes = len(self.classes_)
        self.weights = np.zeros((n_features, n_classes), dtype=np.float64)
        self.bias = np.zeros((1, n_classes), dtype=np.float64)

        for _ in range(self.epochs):
            probs = self._softmax(X @ self.weights + self.bias)
            err = (probs - Y) / n_docs
            grad_w = X.T @ err + self.reg * self.weights
            grad_b = np.sum(err, axis=0, keepdims=True)
            self.weights -= self.lr * grad_w
            self.bias -= self.lr * grad_b
        return self

    def predict_proba(self, texts: List[str]) -> np.ndarray:
        X = self._transform(texts)
        return self._softmax(X @ self.weights + self.bias)


@lru_cache(maxsize=1)
def get_feedback_classifier():
    """Train and cache the lightweight TF-IDF + LogisticRegression classifier."""
    texts = [t for t, _ in DEMO_TRAINING_DATA]
    labels = [y for _, y in DEMO_TRAINING_DATA]
    if SKLEARN_AVAILABLE:
        pipeline = Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, 2),
                        lowercase=True,
                        stop_words="english",
                        token_pattern=r"(?u)[A-Za-z0-9\u0C00-\u0C7F]{2,}",
                    ),
                ),
                ("clf", LogisticRegression(C=2.5, max_iter=500, random_state=42)),
            ]
        )
        pipeline.fit(texts, labels)
        return pipeline
    return PureNumpyTfidfLogistic().fit(texts, labels)


def classify_feedback(text: Optional[str]) -> Dict:
    """Classify customer feedback safely, flagging ambiguous or short inputs."""
    if not text or not str(text).strip():
        return {
            "predicted_theme": "ambiguous_or_unknown",
            "confidence": 0.0,
            "is_ambiguous": True,
            "language": "unknown",
            "model_disclosure": NLP_MODEL_DISCLOSURE,
        }

    cleaned = str(text).strip()
    meaningful_tokens = MEANINGFUL_TOKEN_REGEX.findall(cleaned)
    if len(cleaned) < 5 or len(meaningful_tokens) < 2:
        return {
            "predicted_theme": "ambiguous_or_unknown",
            "confidence": 0.0,
            "is_ambiguous": True,
            "language": detect_feedback_language(cleaned),
            "model_disclosure": NLP_MODEL_DISCLOSURE,
        }

    model = get_feedback_classifier()
    probs = model.predict_proba([cleaned])[0]
    classes = model.classes_
    ranked = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)
    top_label, top_prob = ranked[0]
    second_prob = ranked[1][1] if len(ranked) > 1 else 0.0

    is_ambiguous = (top_prob < CONFIDENCE_THRESHOLD) or ((top_prob - second_prob) < MIN_MARGIN_THRESHOLD)
    final_theme = "ambiguous_or_unknown" if is_ambiguous else str(top_label)

    return {
        "predicted_theme": final_theme,
        "confidence": round(float(top_prob), 3),
        "is_ambiguous": bool(is_ambiguous),
        "language": detect_feedback_language(cleaned),
        "model_disclosure": NLP_MODEL_DISCLOSURE,
    }


def _evaluate_split(samples: List[Tuple[str, str]]) -> Dict:
    total = len(samples)
    correct = 0
    ambiguous = 0
    rows = []
    for text, expected in samples:
        res = classify_feedback(text)
        pred = res["predicted_theme"]
        if res["is_ambiguous"]:
            ambiguous += 1
        if pred == expected:
            correct += 1
        rows.append(
            {
                "text": text,
                "expected": expected,
                "predicted": pred,
                "confidence": res["confidence"],
                "language": res["language"],
                "matched": pred == expected,
            }
        )
    accuracy = round(correct / total, 3) if total else 0.0
    return {
        "sample_count": total,
        "correct_count": correct,
        "ambiguous_count": ambiguous,
        "fixture_accuracy": accuracy,
        "samples": rows,
    }


def evaluate_feedback_classifier() -> Dict:
    """Evaluate the demo classifier on separate held-out English and Telugu/Tenglish fixtures."""
    en_eval = _evaluate_split(DEMO_EVAL_DATA_EN)
    te_eval = _evaluate_split(DEMO_EVAL_DATA_TE)
    return {
        "disclosure": (
            "Measured strictly on a small separate held-out demonstration fixture "
            f"({en_eval['sample_count']} English + {te_eval['sample_count']} Telugu/Tenglish samples). "
            "Not production customer validation."
        ),
        "runtime_mode": "scikit-learn" if SKLEARN_AVAILABLE else "pure-numpy-fallback",
        "training_sample_count": len(DEMO_TRAINING_DATA),
        "english_eval": en_eval,
        "telugu_eval": te_eval,
    }
