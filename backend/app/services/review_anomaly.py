"""Explainable review anomaly flagging (TF-IDF cosine similarity & statistical outliers).

Flags suspicious reviews for human MODERATOR review without altering scores,
review publication state, or audit history.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Engagement, Organization, Review, ReviewState

MIN_NARRATIVE_CHARS = 20

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SEVERITY_RANK = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}


def combine_narrative(strengths: str | None, weaknesses: str | None) -> str:
    parts = [p.strip() for p in (strengths or "", weaknesses or "") if p and p.strip()]
    return " ".join(parts)


def compute_tfidf_cosine_similarities(target_text: str, candidate_texts: list[str]) -> list[float]:
    """Compute TF-IDF cosine similarity between target_text and each candidate text.

    Uses scikit-learn when installed, with a deterministic pure-Python TF-IDF fallback.
    """
    if not candidate_texts:
        return []

    corpus = [target_text, *candidate_texts]
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(lowercase=True, stop_words="english")
        matrix = vectorizer.fit_transform(corpus)
        sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
        return [round(float(max(0.0, min(1.0, s))), 4) for s in sims]
    except ImportError:
        return _pure_python_tfidf_cosine(target_text, candidate_texts)
    except ValueError:
        # e.g., empty vocabulary after stop-word removal
        return [0.0 for _ in candidate_texts]


def _pure_python_tfidf_cosine(target_text: str, candidate_texts: list[str]) -> list[float]:
    docs = [_TOKEN_RE.findall(doc.lower()) for doc in [target_text, *candidate_texts]]
    n_docs = len(docs)
    df: Counter[str] = Counter()
    for tokens in docs:
        for term in set(tokens):
            df[term] += 1

    def _vectorize(tokens: list[str]) -> dict[str, float]:
        if not tokens:
            return {}
        tf = Counter(tokens)
        vec: dict[str, float] = {}
        for term, count in tf.items():
            # Smooth IDF matching scikit-learn's default formula
            idf = math.log((1 + n_docs) / (1 + df[term])) + 1.0
            vec[term] = (count / len(tokens)) * idf
        return vec

    target_vec = _vectorize(docs[0])
    target_norm = math.sqrt(sum(v * v for v in target_vec.values()))
    if target_norm == 0.0:
        return [0.0 for _ in candidate_texts]

    sims: list[float] = []
    for cand_tokens in docs[1:]:
        cand_vec = _vectorize(cand_tokens)
        cand_norm = math.sqrt(sum(v * v for v in cand_vec.values()))
        if cand_norm == 0.0:
            sims.append(0.0)
            continue
        dot = sum(val * cand_vec.get(term, 0.0) for term, val in target_vec.items())
        score = dot / (target_norm * cand_norm)
        sims.append(round(float(max(0.0, min(1.0, score))), 4))
    return sims


def _ensure_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def evaluate_score_outlier(
    target_score: float,
    historical_scores: list[float],
    threshold: float,
) -> dict[str, Any] | None:
    """Return an EXTREME_SCORE_OUTLIER flag dict if abs(delta) >= threshold and n >= 2."""
    if len(historical_scores) < 2:
        return None
    mean_score = sum(historical_scores) / len(historical_scores)
    delta = target_score - mean_score
    if abs(delta) < threshold:
        return None

    severity = "HIGH" if abs(delta) >= threshold * 1.5 else "MEDIUM"
    direction = "above" if delta > 0 else "below"
    return {
        "flag_type": "EXTREME_SCORE_OUTLIER",
        "severity": severity,
        "summary": (
            f"Score {target_score:.1f} is {abs(delta):.1f} points {direction} "
            f"this NGO's historical mean ({mean_score:.1f} across {len(historical_scores)} prior reviews)."
        ),
        "score": round(abs(delta), 2),
        "matched_review_ids": [],
    }


def _compute_overall_severity(flags: list[dict[str, Any]]) -> str:
    if not flags:
        return "NONE"
    return max(flags, key=lambda f: _SEVERITY_RANK.get(f["severity"], 0))["severity"]


def analyze_review_anomalies(db: Session, review_id: UUID) -> dict[str, Any]:
    """Analyze a single Review against other non-superseded reviews for anomalies."""
    settings = get_settings()
    sim_threshold = settings.ANOMALY_TEXT_SIMILARITY_THRESHOLD
    dev_threshold = settings.ANOMALY_SCORE_DEVIATION_THRESHOLD
    burst_hours = settings.ANOMALY_BURST_HOURS
    burst_count = settings.ANOMALY_BURST_COUNT

    target_row = db.execute(
        select(Review, Engagement)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .where(Review.id == review_id)
    ).first()
    if target_row is None:
        raise LookupError(f"Review not found: {review_id}")

    target, target_eng = target_row

    other_rows = db.execute(
        select(Review, Engagement)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .where(
            Review.id != target.id,
            Review.state != ReviewState.SUPERSEDED,
        )
    ).all()

    flags: list[dict[str, Any]] = []

    # 1. COPY_PASTE_NARRATIVE (TF-IDF cosine similarity)
    target_text = combine_narrative(target.narrative_strengths, target.narrative_weaknesses)
    if len(target_text) >= MIN_NARRATIVE_CHARS:
        candidates: list[tuple[Review, str]] = []
        for other, _other_eng in other_rows:
            other_text = combine_narrative(
                other.narrative_strengths, other.narrative_weaknesses
            )
            if len(other_text) >= MIN_NARRATIVE_CHARS:
                candidates.append((other, other_text))

        if candidates:
            sims = compute_tfidf_cosine_similarities(
                target_text, [txt for _, txt in candidates]
            )
            matched_ids: list[str] = []
            max_sim = 0.0
            for (other, _), sim in zip(candidates, sims):
                if sim >= sim_threshold:
                    matched_ids.append(str(other.id))
                    if sim > max_sim:
                        max_sim = sim

            if matched_ids:
                severity = "HIGH" if max_sim >= 0.95 else "MEDIUM"
                flags.append(
                    {
                        "flag_type": "COPY_PASTE_NARRATIVE",
                        "severity": severity,
                        "summary": (
                            f"Narrative text shows {max_sim * 100:.0f}% TF-IDF similarity "
                            f"with {len(matched_ids)} other review(s)."
                        ),
                        "score": round(max_sim, 4),
                        "matched_review_ids": matched_ids,
                    }
                )

    # 2. EXTREME_SCORE_OUTLIER (vs. same NGO historical mean, n >= 2)
    same_ngo_others = [
        other for other, other_eng in other_rows if other_eng.ngo_org_id == target_eng.ngo_org_id
    ]
    outlier_flag = evaluate_score_outlier(
        target_score=target.computed_score,
        historical_scores=[r.computed_score for r in same_ngo_others],
        threshold=dev_threshold,
    )
    if outlier_flag is not None:
        outlier_flag["matched_review_ids"] = [str(r.id) for r in same_ngo_others]
        flags.append(outlier_flag)

    # 3. SUSPICIOUS_REVIEW_BURST (>= burst_count reviews for same NGO within burst_hours)
    target_ts = _ensure_utc(target.created_at)
    window = timedelta(hours=burst_hours)
    burst_peers = [
        other
        for other in same_ngo_others
        if abs(_ensure_utc(other.created_at) - target_ts) <= window
    ]
    total_in_window = len(burst_peers) + 1  # include target review itself
    if total_in_window >= burst_count:
        severity = "HIGH" if total_in_window >= burst_count + 2 else "LOW"
        flags.append(
            {
                "flag_type": "SUSPICIOUS_REVIEW_BURST",
                "severity": severity,
                "summary": (
                    f"{total_in_window} reviews submitted for this NGO within "
                    f"{burst_hours} hours (threshold: {burst_count})."
                ),
                "score": float(total_in_window),
                "matched_review_ids": [str(r.id) for r in burst_peers],
            }
        )

    return {
        "review_id": str(target.id),
        "ngo_org_id": str(target_eng.ngo_org_id),
        "is_flagged": len(flags) > 0,
        "severity": _compute_overall_severity(flags),
        "flag_count": len(flags),
        "flags": flags,
    }


def list_flagged_reviews(db: Session, limit: int = 50) -> list[dict[str, Any]]:
    """Scan recent non-superseded reviews and return flagged anomaly summaries."""
    rows = db.execute(
        select(Review, Engagement, Organization)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .join(Organization, Engagement.ngo_org_id == Organization.id)
        .where(Review.state != ReviewState.SUPERSEDED)
        .order_by(Review.created_at.desc())
        .limit(limit)
    ).all()

    flagged_items: list[dict[str, Any]] = []
    for rev, eng, ngo_org in rows:
        report = analyze_review_anomalies(db, rev.id)
        if report["is_flagged"]:
            flagged_items.append(
                {
                    **report,
                    "engagement_id": str(eng.id),
                    "engagement_title": eng.title,
                    "ngo_name": ngo_org.name,
                    "computed_score": rev.computed_score,
                    "review_state": rev.state.value,
                    "created_at": _ensure_utc(rev.created_at).isoformat(),
                }
            )

    flagged_items.sort(
        key=lambda item: (
            -_SEVERITY_RANK.get(item["severity"], 0),
            item["created_at"],
        )
    )
    # Keep newest first within each severity bucket
    flagged_items.sort(key=lambda item: item["created_at"], reverse=True)
    flagged_items.sort(key=lambda item: _SEVERITY_RANK.get(item["severity"], 0), reverse=True)
    return flagged_items
