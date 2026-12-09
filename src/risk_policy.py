"""Three-outcome risk policy above the calibrated binary model."""

SAFE = "SAFE"
UNVERIFIED = "COULDN'T VERIFY"
PHISHING = "PHISHING"
OUTCOMES = (SAFE, UNVERIFIED, PHISHING)

MIN_ACTIVE_FEATURES = 2


def usable_texts(pipeline, texts, minimum=MIN_ACTIVE_FEATURES):
    """Require at least two distinct nonzero TF-IDF features by default."""
    vectors = pipeline.named_steps["tfidf"].transform(texts)
    return vectors.getnnz(axis=1) >= minimum


def classify_risk(score, policy):
    if score < policy["safe_threshold"]:
        return SAFE
    if score >= policy["phishing_threshold"]:
        return PHISHING
    return UNVERIFIED
