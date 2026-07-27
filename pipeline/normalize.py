"""Snap OCR-noisy field values to clean canonical forms.

Fields with closed vocabularies (species, worlds, visa classes, purposes)
fuzzy-match to the nearest known value; values with strict formats
(sponsor IDs, dates, fee enums) are re-extracted by pattern from the noisy
line. Values that match nothing are kept only if format-plausible, so
genuinely novel values pass through rather than being forced to fit.
"""
from __future__ import annotations

import difflib
import re

from .policy import LEARNED_PURPOSES, LEARNED_SPECIES, LEARNED_WORLDS, VISA_CLASSES

SPONSOR_LOOSE_RE = re.compile(r"S[PF]N[-–—.\s]?\s*(\d{4})", re.I)
DATE_LOOSE_RE = re.compile(r"(\d{4})[-/.](\d{2})[-/.](\d{2})")
VISA_LOOSE_RE = re.compile(r"(XW|DIP|MED|TRANSIT)\s?[-–—]?\s?([0-9lIO])", re.I)
FEE_WORDS = ["paid", "waived", "unpaid", "unknown"]
DIGIT_FIXES = str.maketrans({"l": "1", "I": "1", "O": "0", "o": "0"})


def fuzzy(value, vocab, cutoff=0.75):
    """Nearest vocab entry above cutoff, else None. Case-insensitive."""
    if not value:
        return None
    lowered = {v.lower(): v for v in vocab}
    if value.lower() in lowered:
        return lowered[value.lower()]
    match = difflib.get_close_matches(value.lower(), list(lowered), n=1, cutoff=cutoff)
    return lowered[match[0]] if match else None


def clean_sponsor(value):
    m = SPONSOR_LOOSE_RE.search(value or "")
    return f"SPN-{m.group(1)}" if m else ""


def clean_date(value):
    m = DATE_LOOSE_RE.search(value or "")
    if not m:
        return ""
    candidate = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # must be a real calendar date: OCR garble like 2026-04-43 passes the
    # format regex but is not evidence of anything
    import datetime
    try:
        datetime.date.fromisoformat(candidate)
    except ValueError:
        return ""
    return candidate


def clean_visa(value):
    m = VISA_LOOSE_RE.search(value or "")
    if m:
        digit = m.group(2).translate(DIGIT_FIXES)
        candidate = f"{m.group(1).upper()}-{digit}"
        if candidate in VISA_CLASSES:
            return candidate
    return fuzzy(value, VISA_CLASSES, cutoff=0.7) or ""


def clean_fee(value):
    lowered = (value or "").lower()
    # word-boundary match: "paid" is a substring of "unpaid", so bare
    # substring checks misread unpaid fees as paid
    m = re.search(r"\b(unpaid|waived|unknown|paid)\b", lowered)
    if m:
        return m.group(1)
    hit = fuzzy(lowered.split()[0] if lowered.split() else "", FEE_WORDS, cutoff=0.75)
    return hit or ""


def clean_species(value):
    hit = fuzzy((value or "").strip().replace(" ", "_"), LEARNED_SPECIES, cutoff=0.72)
    if hit:
        return hit
    # unseen but plausible: UPPER_SNAKE tokens
    candidate = (value or "").strip()
    return candidate if re.fullmatch(r"[A-Z][A-Z_]{3,30}", candidate) else ""


def clean_world(value):
    hit = fuzzy(value, LEARNED_WORLDS, cutoff=0.72)
    if hit:
        return hit
    candidate = (value or "").strip()
    return candidate if re.fullmatch(r"[A-Za-z][A-Za-z0-9 .'-]{2,30}", candidate) else ""


def clean_purpose(value):
    hit = fuzzy(value, LEARNED_PURPOSES, cutoff=0.72)
    if hit:
        return hit
    candidate = (value or "").strip().lower()
    return candidate if re.fullmatch(r"[a-z][a-z ]{2,40}", candidate) else ""


def clean_name(value):
    candidate = (value or "").strip()
    # names never contain field-label punctuation or digits
    if ":" in candidate or re.search(r"\d", candidate):
        return ""
    candidate = re.sub(r"[^A-Za-z' -]", "", candidate).strip()
    words = [w for w in candidate.split() if len(w) >= 2]
    return " ".join(words) if 1 < len(words) <= 4 else ""


CLEANERS = {
    "sponsor_id": clean_sponsor,
    "arrival_date": clean_date,
    "visa_class": clean_visa,
    "fee_status": clean_fee,
    "species_code": clean_species,
    "home_world": clean_world,
    "declared_purpose": clean_purpose,
    "applicant_name": clean_name,
}


def clean_fields(fields):
    return {key: CLEANERS[key](value) if key in CLEANERS else value for key, value in fields.items()}
