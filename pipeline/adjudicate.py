"""Adjudication rules from the public MIB Field Manual.

Baseline policy engine; edge cases beyond the manual get tuned against
train_labels.csv.
"""
from __future__ import annotations

from .extract import DISQUALIFYING_FLAGS, REVIEW_FLAGS
from .policy import PUBLIC_REVOKED_SPONSORS as REVOKED_SPONSORS
from .policy import VISA_CLASSES


def adjudicate(record):
    """Return (adjudication, confidence) for an extracted record."""
    fields = record["fields"]
    flags = set(record["flags"])

    # A visible signed adjudicator note is the top of the evidence
    # precedence order: when present it decides the case.
    if record.get("manual_finding"):
        confidence = 0.97 if not record.get("ocr_pages") else 0.90
        return record["manual_finding"], confidence

    if record.get("finding_damaged"):
        # an adjudicator note exists but its decision is unreadable
        return "NEEDS_REVIEW", 0.55
    visa = fields.get("visa_class", "").strip().upper()
    sponsor = fields.get("sponsor_id", "").strip().upper()
    fee = fields.get("fee_status", "").strip().lower()

    disqualifying = flags & set(DISQUALIFYING_FLAGS)
    review = flags & set(REVIEW_FLAGS)

    if disqualifying:
        return "DENIED", 0.9

    if sponsor in REVOKED_SPONSORS:
        return "DENIED", 0.85

    if visa == "TRANSIT-7":
        return "DENIED", 0.8

    if fee == "unpaid":
        return "DENIED", 0.8

    if fee == "unknown" or not fee:
        return "NEEDS_REVIEW", 0.7

    if review:
        return "NEEDS_REVIEW", 0.75

    if visa not in VISA_CLASSES:
        return "NEEDS_REVIEW", 0.6

    if not sponsor and visa != "DIP-1":
        return "NEEDS_REVIEW", 0.65

    if fee == "waived" and visa != "DIP-1":
        # acceptable only with a visible hardship waiver; treat as review until
        # waiver detection exists
        return "NEEDS_REVIEW", 0.55

    if not fields.get("applicant_name") or not fields.get("arrival_date"):
        return "NEEDS_REVIEW", 0.6

    if record.get("damaged_fields"):
        return "NEEDS_REVIEW", 0.6

    if record.get("flags_damaged"):
        # the risk panel itself was destroyed: flags are unknown, not clean
        return "NEEDS_REVIEW", 0.6

    return "APPROVED", 0.8
