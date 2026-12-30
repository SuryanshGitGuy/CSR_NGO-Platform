"""Evidence integrity & duplicate/recycled photo detection using dHash Hamming distance."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Engagement, Evidence, Milestone, Organization

_MATCH_PRIORITY = {
    "EXACT_SHA256": 0,
    "EXACT_DHASH": 1,
    "NEAR_DHASH": 2,
}


def compute_hamming_distance(hash_a: str, hash_b: str) -> int:
    """Compute bit-level Hamming distance between two 64-bit hex dHash strings."""
    if not isinstance(hash_a, str) or not isinstance(hash_b, str):
        raise ValueError("Perceptual hashes must be hex strings")

    a = hash_a.strip().lower()
    b = hash_b.strip().lower()
    if len(a) != 16 or len(b) != 16:
        raise ValueError(
            f"Expected 16-char 64-bit hex dHash strings, got lengths {len(a)} and {len(b)}"
        )

    try:
        val_a = int(a, 16)
        val_b = int(b, 16)
    except ValueError as exc:
        raise ValueError("Perceptual hashes must contain valid hexadecimal characters") from exc

    return (val_a ^ val_b).bit_count()


def check_evidence_duplicates(db: Session, evidence_id: UUID) -> dict[str, Any]:
    """Compare target Evidence against all other Evidence rows across the platform."""
    settings = get_settings()
    exact_threshold = settings.DHASH_EXACT_THRESHOLD
    near_threshold = settings.DHASH_NEAR_THRESHOLD

    target_row = db.execute(
        select(Evidence, Milestone, Engagement)
        .join(Milestone, Evidence.milestone_id == Milestone.id)
        .join(Engagement, Milestone.engagement_id == Engagement.id)
        .where(Evidence.id == evidence_id)
    ).first()
    if target_row is None:
        raise LookupError(f"Evidence not found: {evidence_id}")

    target, _target_ms, target_eng = target_row

    other_rows = db.execute(
        select(Evidence, Milestone, Engagement, Organization)
        .join(Milestone, Evidence.milestone_id == Milestone.id)
        .join(Engagement, Milestone.engagement_id == Engagement.id)
        .join(Organization, Engagement.ngo_org_id == Organization.id)
        .where(Evidence.id != target.id)
    ).all()

    matches: list[dict[str, Any]] = []
    for other, other_ms, other_eng, ngo_org in other_rows:
        match_type: str | None = None
        hamming_dist: int | None = None

        if target.perceptual_hash and other.perceptual_hash:
            try:
                hamming_dist = compute_hamming_distance(
                    target.perceptual_hash, other.perceptual_hash
                )
            except ValueError:
                hamming_dist = None

        if other.file_sha256 == target.file_sha256:
            match_type = "EXACT_SHA256"
            if hamming_dist is None:
                hamming_dist = 0
        elif hamming_dist is not None:
            if hamming_dist <= exact_threshold:
                match_type = "EXACT_DHASH"
            elif hamming_dist <= near_threshold:
                match_type = "NEAR_DHASH"

        if match_type is not None:
            matches.append(
                {
                    "matched_evidence_id": str(other.id),
                    "milestone_id": str(other_ms.id),
                    "engagement_id": str(other_eng.id),
                    "engagement_title": other_eng.title,
                    "ngo_name": ngo_org.name,
                    "same_engagement": other_eng.id == target_eng.id,
                    "match_type": match_type,
                    "hamming_distance": hamming_dist if hamming_dist is not None else 0,
                    "captured_at": other.captured_at.isoformat(),
                }
            )

    matches.sort(
        key=lambda m: (_MATCH_PRIORITY.get(m["match_type"], 99), m["hamming_distance"])
    )

    return {
        "evidence_id": str(target.id),
        "is_flagged": len(matches) > 0,
        "match_count": len(matches),
        "matches": matches,
    }
