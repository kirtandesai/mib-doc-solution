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


BOILER_VALUE_RE = re.compile(r"synthetic|hiring|challenge|document|packet|page \d", re.I)
CAPS_JUNK_RE = re.compile(r"\s+[A-Z]{3,}(\s+[A-Z]{3,})*$")  # trailing captions: "... PASSPORT IMAGE"


def fuzzy(value, vocab, cutoff=0.75):
    """Nearest vocab entry above cutoff, else None. Case-insensitive."""
    if not value:
        return None
    lowered = {v.lower(): v for v in vocab}
    if value.lower() in lowered:
        return lowered[value.lower()]
    match = difflib.get_close_matches(value.lower(), list(lowered), n=1, cutoff=cutoff)
    return lowered[match[0]] if match else None


def fuzzy_margin(value, vocab, cutoff, margin=0.08):
    """Vocab snap at a lower cutoff, safe only with a margin over the
    runner-up; also accepts unique-prefix truncations ("Luyt" -> Luyten-b)."""
    if not value:
        return None
    v = value.lower().strip()
    prefix_hits = [e for e in vocab if len(v) >= 4 and e.lower().startswith(v)]
    if len(prefix_hits) == 1:
        return prefix_hits[0]
    scored = sorted(((difflib.SequenceMatcher(None, v, e.lower()).ratio(), e) for e in vocab), reverse=True)
    (best, entry), (second, _) = scored[0], scored[1] if len(scored) > 1 else (0.0, "")
    if best >= cutoff and best - second >= margin:
        return entry
    return None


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
    v = (value or "").strip().replace(" ", "_")
    hit = fuzzy(v, LEARNED_SPECIES, cutoff=0.72) or fuzzy_margin(v, LEARNED_SPECIES, cutoff=0.60)
    if hit:
        return hit
    # unseen but plausible: UPPER_SNAKE tokens
    candidate = (value or "").strip()
    return candidate if re.fullmatch(r"[A-Z][A-Z_]{3,30}", candidate) else ""


def clean_world(value):
    value = CAPS_JUNK_RE.sub("", value or "").strip()
    if BOILER_VALUE_RE.search(value):
        return ""
    hit = fuzzy(value, LEARNED_WORLDS, cutoff=0.72) or fuzzy_margin(value, LEARNED_WORLDS, cutoff=0.60)
    if hit:
        return hit
    candidate = value.strip()
    return candidate if re.fullmatch(r"[A-Za-z][A-Za-z0-9 .'-]{2,30}", candidate) else ""


def clean_purpose(value):
    if BOILER_VALUE_RE.search(value or ""):
        return ""
    hit = fuzzy(value, LEARNED_PURPOSES, cutoff=0.72) or fuzzy_margin(value, LEARNED_PURPOSES, cutoff=0.62)
    if hit:
        return hit
    candidate = (value or "").strip().lower()
    return candidate if re.fullmatch(r"[a-z][a-z ]{2,40}", candidate) else ""


def repair_year(date_str, reference):
    """Repair OCR digit errors in the year against the corpus era.

    Dates far beyond the reference ("2028-06-28" for 2026) are systematic
    digit misreads. Try every single-digit year substitution; accept only
    when exactly one candidate lands in the plausible window.
    """
    import datetime

    try:
        d = datetime.date.fromisoformat(date_str)
    except (TypeError, ValueError):
        return date_str
    lo, hi = reference - datetime.timedelta(days=1500), reference + datetime.timedelta(days=90)
    if lo <= d <= hi:
        return date_str
    year = date_str[:4]

    def in_window(subs):
        candidates = set()
        for i in range(4):
            for digit in subs.get(year[i], ""):
                try:
                    cand = datetime.date.fromisoformat(year[:i] + digit + year[i + 1:] + date_str[4:])
                except ValueError:
                    continue
                if lo <= cand <= hi:
                    candidates.add(cand)
        return candidates

    # tier 1: shape-confusable digit pairs (8<->6, 0<->6, 5<->0), the
    # misreads actually observed; tier 2: any digit, only if tier 1 is empty
    confusable = in_window({"8": "6", "6": "8", "0": "6", "5": "0"})
    if len(confusable) == 1:
        return confusable.pop().isoformat()
    if not confusable:
        broad = in_window({d: "0123456789".replace(d, "") for d in "0123456789"})
        if len(broad) == 1:
            return broad.pop().isoformat()
    return date_str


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
