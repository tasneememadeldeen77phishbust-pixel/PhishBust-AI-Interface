"""Load a saved PhishBust v2 model bundle and score prepared email text."""

import math
import os
from pathlib import Path

from preprocessing import MISSING_SUBJECTS, clean_text
from risk_policy import UNVERIFIED, classify_risk, usable_texts

WORKSPACE = Path(__file__).resolve().parents[1]


def compose_email(subject, body):
    """Join a prepared subject and body in the format used during training."""
    return f"{subject}\n{body}" if subject else body


def prepare_email_text(subject, body):
    subject = clean_text(subject)
    body = clean_text(body)
    if subject.casefold() in MISSING_SUBJECTS:
        subject = ""
    return compose_email(subject, body) if body else ""


def analysis_failure(reason):
    return {
        "classification": UNVERIFIED,
        "risk_score": None,
        "status": "analysis_failed",
        "reason": reason,
    }


def valid_policy(policy):
    if not isinstance(policy, dict):
        return False
    safe = policy.get("safe_threshold")
    phishing = policy.get("phishing_threshold")
    minimum = policy.get("minimum_active_features")
    return (
        isinstance(safe, (float, int))
        and isinstance(phishing, (float, int))
        and 0 <= safe < phishing <= 100
        and isinstance(minimum, int)
        and minimum > 0
    )


def analyze_email(bundle, subject, body):
    policy = bundle.get("risk_policy") if isinstance(bundle, dict) else None
    if not valid_policy(policy):
        return analysis_failure("missing_risk_policy")
    try:
        text = prepare_email_text(subject, body)
        if not text:
            return analysis_failure("missing_email_text")
        estimator = bundle["estimator"]
        pipeline = estimator.estimator.estimator  # The fitted pipeline inside FrozenEstimator.
        if not usable_texts(pipeline, [text], policy["minimum_active_features"])[0]:
            return analysis_failure("insufficient_recognized_text")
        score = 100 * float(estimator.predict_proba([text])[0, 1])
        if not math.isfinite(score) or not 0 <= score <= 100:
            return analysis_failure("invalid_model_score")
        classification = classify_risk(score, policy)
    except Exception:
        # A broken or incompatible model should never produce a SAFE verdict.
        return analysis_failure("inference_failed")
    return {
        "classification": classification,
        "risk_score": score,
        "status": "uncertain" if classification == UNVERIFIED else "analyzed",
        "reason": "score_between_thresholds" if classification == UNVERIFIED else None,
    }


def latest_model():
    configured = os.environ.get("PHISHBUST_MODEL_PATH")
    if configured:
        path = Path(configured)
        if path.is_file():
            return path
        raise FileNotFoundError(f"Configured PHISHBUST_MODEL_PATH does not exist: {path}")

    models = sorted((WORKSPACE / "models").glob("*.joblib"), reverse=True)
    for model in models:
        if (WORKSPACE / "reports" / model.stem / "metrics.json").is_file():
            return model
    if models:
        return models[0]
    raise FileNotFoundError(
        "No trained model bundle found. Place the .joblib file in models/ or set PHISHBUST_MODEL_PATH."
    )
