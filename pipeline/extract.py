"""Field extraction from a single MIB case packet PDF.

First pass: visible text-layer extraction only. Pages are structured
key/value documents (label line followed by value line). OCR fallback for
image-only pages comes later.
"""
from __future__ import annotations

import re

import fitz  # PyMuPDF

DISQUALIFYING_FLAGS = [
    "memory_tampering",
    "planetary_embargo",
    "active_warrant",
    "biohazard_red",
]
REVIEW_FLAGS = [
    "identity_conflict",
    "sponsor_mismatch",
    "illegible_biometrics",
    "rescinded_denial",
]
ALL_FLAGS = DISQUALIFYING_FLAGS + REVIEW_FLAGS

CASE_ID_RE = re.compile(r"MIB-\d{6}")
SPONSOR_RE = re.compile(r"SPN-\d{4}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Label -> output field, in "label line followed by value line" layout.
FIELD_LABELS = {
    "Applicant": "applicant_name",
    "Species Code": "species_code",
    "Home World": "home_world",
    "Visa Class": "visa_class",
    "Sponsor ID": "sponsor_id",
    "Arrival Date": "arrival_date",
    "Declared Purpose": "declared_purpose",
    "Fee Status": "fee_status",
}


def page_lines(page):
    return [line.strip() for line in page.get_text().splitlines() if line.strip()]


def parse_kv(lines):
    """Map label lines to the following value line."""
    fields = {}
    for i, line in enumerate(lines[:-1]):
        label = line.rstrip(":").strip()
        if label in FIELD_LABELS and FIELD_LABELS[label] not in fields:
            fields[FIELD_LABELS[label]] = lines[i + 1].strip()
        elif ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if key in FIELD_LABELS and value and FIELD_LABELS[key] not in fields:
                fields[FIELD_LABELS[key]] = value
    return fields


def find_flags(text):
    """Scan visible text for known risk-flag tokens (underscore or spaced)."""
    lowered = text.lower()
    found = []
    for flag in ALL_FLAGS:
        spaced = flag.replace("_", " ")
        if flag in lowered or spaced in lowered:
            found.append(flag)
    return found


def extract_packet(pdf_path):
    """Return a dict of raw extracted evidence for one packet."""
    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        lines = page_lines(page)
        text = "\n".join(lines)
        pages.append({"lines": lines, "text": text})
    doc.close()

    full_text = "\n".join(p["text"] for p in pages)

    # Evidence precedence within the text layer: intake form beats other pages.
    intake_fields = {}
    other_fields = {}
    fee_fields = {}
    for p in pages:
        kv = parse_kv(p["lines"])
        if "FORM I-8090" in p["text"]:
            intake_fields.update({k: v for k, v in kv.items() if k not in intake_fields})
        elif "Fee Receipt" in p["text"]:
            fee_fields.update(kv)
        else:
            other_fields.update({k: v for k, v in kv.items() if k not in other_fields})

    fields = {}
    for key in FIELD_LABELS.values():
        fields[key] = intake_fields.get(key) or fee_fields.get(key) or other_fields.get(key) or ""

    case_ids = CASE_ID_RE.findall(full_text)
    case_id = max(set(case_ids), key=case_ids.count) if case_ids else ""

    flags = find_flags(full_text)
    fields, damaged = sanitize_fields(fields)

    return {
        "case_id": case_id,
        "fields": fields,
        "flags": flags,
        "damaged_fields": damaged,
        "num_pages": len(pages),
        "full_text": full_text,
    }


FEE_VALUES = {"paid", "waived", "unpaid", "unknown"}
DAMAGE_RE = re.compile(r"unreadable|illegible|washed out|obscured|blank|redacted|torn", re.I)

FIELD_VALIDATORS = {
    "sponsor_id": lambda v: bool(SPONSOR_RE.fullmatch(v.upper())),
    "arrival_date": lambda v: bool(DATE_RE.fullmatch(v)),
    "fee_status": lambda v: v.lower() in FEE_VALUES,
}


def sanitize_fields(fields):
    """Blank out values that fail format checks; report which were visibly damaged."""
    damaged = []
    clean = {}
    for key, value in fields.items():
        value = (value or "").strip()
        if value and DAMAGE_RE.search(value):
            damaged.append(key)
            value = ""
        validator = FIELD_VALIDATORS.get(key)
        if value and validator and not validator(value):
            damaged.append(key)
            value = ""
        clean[key] = value
    return clean, damaged
