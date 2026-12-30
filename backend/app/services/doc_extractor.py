"""AI-assisted certificate extraction for Indian statutory NGO documents.

Supports CSR_1, REG_12A, and REG_80G using the Google GenAI SDK with
structured JSON output, plus a deterministic mock fallback for local dev.
Extraction NEVER auto-approves documents; human verifiers remain authoritative.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.services.storage import get_storage_backend

SUPPORTED_DOC_TYPES = frozenset({"CSR_1", "REG_12A", "REG_80G"})


class CertificateExtractionSchema(BaseModel):
    doc_type: str
    doc_number: str | None = None
    entity_name: str | None = None
    pan_or_darpan: str | None = None
    issued_date: str | None = None
    valid_until: str | None = None
    issuing_authority: str | None = None
    mismatches: list[str] = Field(default_factory=list)
    notes: str | None = None
    confidence: float = 0.0


def clamp_confidence(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    if numeric < 0.0:
        return 0.0
    if numeric > 1.0:
        return 1.0
    return round(numeric, 4)


def _guess_mime_type(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    explicit = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    if ext in explicit:
        return explicit[ext]
    guessed, _ = mimetypes.guess_type(file_path)
    return guessed or "application/octet-stream"


def _read_document_bytes(file_path: str) -> bytes:
    storage = get_storage_backend()
    if storage.exists(file_path):
        return storage.read(file_path)
    candidate = Path(file_path)
    if candidate.is_file():
        return candidate.read_bytes()
    raise FileNotFoundError(f"Document file not found in storage: {file_path}")


def _build_mock_extraction(file_path: str, doc_type: str) -> dict[str, Any]:
    digest = hashlib.sha256(f"{doc_type}:{Path(file_path).name}".encode("utf-8")).hexdigest()
    digits = "".join(ch for ch in str(int(digest[:8], 16)) if ch.isdigit()).zfill(5)[:5]
    alpha = "".join(chr(65 + (int(digest[i : i + 2], 16) % 26)) for i in (0, 2, 4))

    entity_hint = Path(file_path).stem.replace("_", " ").replace("-", " ").title()
    if len(entity_hint) > 40:
        entity_hint = entity_hint[:40].strip()

    if doc_type == "CSR_1":
        return {
            "doc_type": "CSR_1",
            "doc_number": f"CSR000{digits}",
            "entity_name": f"{entity_hint} Foundation",
            "pan_or_darpan": f"AA{alpha}1234E",
            "issued_date": "2024-04-15",
            "valid_until": None,
            "issuing_authority": "Ministry of Corporate Affairs (MCA), Govt. of India",
            "mismatches": [],
            "notes": "Deterministic mock extraction (no live Gemini API call). Verify CSR-1 number against MCA portal.",
            "confidence": clamp_confidence(0.91),
            "source": "mock_fallback",
        }

    if doc_type == "REG_12A":
        return {
            "doc_type": "REG_12A",
            "doc_number": f"AA{alpha}1234XE20261",
            "entity_name": f"{entity_hint} Trust",
            "pan_or_darpan": f"AA{alpha}1234E",
            "issued_date": "2024-06-01",
            "valid_until": "2029-03-31",
            "issuing_authority": "Principal Commissioner of Income Tax (Exemptions)",
            "mismatches": [],
            "notes": "Deterministic mock extraction (no live Gemini API call). Verify Form 10AC provisional/final validity dates.",
            "confidence": clamp_confidence(0.88),
            "source": "mock_fallback",
        }

    # REG_80G
    return {
        "doc_type": "REG_80G",
        "doc_number": f"AA{alpha}1234XF20261",
        "entity_name": f"{entity_hint} Trust",
        "pan_or_darpan": f"AA{alpha}1234E",
        "issued_date": "2024-06-10",
        "valid_until": "2029-03-31",
        "issuing_authority": "Principal Commissioner of Income Tax (Exemptions)",
        "mismatches": [],
        "notes": "Deterministic mock extraction (no live Gemini API call). Confirm 80G deduction approval status manually.",
        "confidence": clamp_confidence(0.76),
        "source": "mock_fallback",
    }


def _extract_with_gemini(file_bytes: bytes, mime_type: str, doc_type: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    settings = get_settings()
    client = genai.Client(api_key=settings.GEMINI_API_KEY)

    prompt = (
        f"You are verifying an Indian statutory NGO compliance certificate of type {doc_type}. "
        "Extract the structured fields accurately as JSON matching the schema. "
        "Use null for any field not clearly visible in the document. "
        "Dates must be formatted as YYYY-MM-DD when available. "
        "Set confidence between 0.0 and 1.0 reflecting overall legibility and certainty. "
        "List any internal inconsistencies, expired dates, or legibility concerns in mismatches."
    )

    response = client.models.generate_content(
        model=settings.GEMINI_MODEL,
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=CertificateExtractionSchema,
            temperature=0.0,
        ),
    )

    raw_text = response.text or "{}"
    parsed = json.loads(raw_text)
    validated = CertificateExtractionSchema.model_validate(parsed)

    result = validated.model_dump()
    result["doc_type"] = doc_type
    result["confidence"] = clamp_confidence(result.get("confidence"))
    result["mismatches"] = [str(m) for m in (result.get("mismatches") or [])]
    result["source"] = "gemini"
    return result


def append_mismatch_warnings(
    extracted: dict[str, Any],
    submitted_doc_number: str | None,
) -> dict[str, Any]:
    """Compare extracted doc_number with user-submitted doc_number and append a clear warning if different."""
    result = dict(extracted)
    mismatches = list(result.get("mismatches") or [])

    ext_num = (result.get("doc_number") or "").strip()
    sub_num = (submitted_doc_number or "").strip()

    if ext_num and sub_num and ext_num.lower() != sub_num.lower():
        warning = (
            f"Document number mismatch: submitted '{sub_num}' "
            f"does not match extracted '{ext_num}'."
        )
        if warning not in mismatches:
            mismatches.append(warning)

    result["mismatches"] = mismatches
    result["confidence"] = clamp_confidence(result.get("confidence"))
    return result


def extract_document_fields(file_path: str, doc_type: str) -> dict[str, Any]:
    """Extract structured certificate metadata from a stored PDF or image.

    Returns a normalized dict with fields matching the Build 2A extraction contract,
    plus a `source` indicator (`gemini`, `mock_fallback`, or `unsupported`).
    """
    normalized_type = (doc_type or "").strip().upper()

    if normalized_type not in SUPPORTED_DOC_TYPES:
        return {
            "doc_type": normalized_type,
            "doc_number": None,
            "entity_name": None,
            "pan_or_darpan": None,
            "issued_date": None,
            "valid_until": None,
            "issuing_authority": None,
            "mismatches": [],
            "notes": (
                f"AI extraction is optimized for CSR_1, REG_12A, and REG_80G; "
                f"skipped detailed extraction for {normalized_type}."
            ),
            "confidence": 0.0,
            "source": "unsupported",
        }

    settings = get_settings()
    mode = settings.AI_EXTRACTION_MODE
    has_key = bool((settings.GEMINI_API_KEY or "").strip())

    if mode == "mock" or (mode == "auto" and not has_key):
        return _build_mock_extraction(file_path, normalized_type)

    if mode == "gemini" and not has_key:
        raise RuntimeError("GEMINI_API_KEY is required when AI_EXTRACTION_MODE=gemini")

    file_bytes = _read_document_bytes(file_path)
    mime_type = _guess_mime_type(file_path)
    return _extract_with_gemini(file_bytes, mime_type, normalized_type)
