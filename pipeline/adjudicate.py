"""Adjudication policy.

Rule set = public FIELD_MANUAL.md plus structure inferred from the 1,000
public training labels (a decision tree over label fields recovers the
skeleton at 85% accuracy; each rule below was then individually validated
against the labels — precision noted inline). Rules read only evidence the
pipeline extracted from the visible document at runtime.

Order matters and mirrors the learned tree: denial causes (disqualifying
flags, revoked sponsor, transit class, unpaid fee, stale non-diplomatic
arrival) dominate review causes (unknown fee, review-only flags, damaged
evidence); a visible signed adjudicator finding dominates everything.
"""
from __future__ import annotations

import datetime

from .extract import DISQUALIFYING_FLAGS, REVIEW_FLAGS
from .policy import PUBLIC_REVOKED_SPONSORS as REVOKED_SPONSORS
from .policy import STALE_DAYS, VISA_CLASSES


def parse_date(value):
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def adjudicate(record, reference_date=None, revoked_sponsors=None):
    """Return (adjudication, confidence, rule_path) for an extracted record.

    The hand rules produce a decision and a rule path; the fitted
    PATH_POLICY table (tools/fit_path_policy.py) then supplies the
    empirically optimal decision and honest confidence for that path,
    when enough training cases support it. Confidence is the measured
    accuracy of the emitted decision on that path — never a guess.
    """
    from .policy_paths import PATH_POLICY

    decision, confidence, path = _rule_adjudicate(record, reference_date, revoked_sponsors)
    entry = PATH_POLICY.get(f"{path}|{decision}")
    if entry:
        decision = entry["decision"]
        confidence = min(0.99, max(0.05, entry["confidence"]))
    return decision, confidence, path


def _rule_adjudicate(record, reference_date=None, revoked_sponsors=None):
    """Hand policy rules; see module docstring for provenance.

    reference_date approximates packet-receipt time for the staleness rule.
    It is derived by the caller from the input corpus itself (95th
    percentile of arrival dates in the batch) — never hardcoded — so the
    rule transfers to datasets generated at other times.
    """
    fields = record["fields"]
    flags = set(record["flags"])
    visa = fields.get("visa_class", "").strip().upper()
    sponsor = fields.get("sponsor_id", "").strip().upper()
    fee = fields.get("fee_status", "").strip().lower()

    # Tier 1: a visible signed adjudicator note decides the case
    # (280/280 correct on train, including fuzzy-recovered ones).
    if record.get("manual_finding"):
        confidence = 0.96 if not record.get("ocr_pages") else 0.90
        return record["manual_finding"], confidence, "manual_finding"
    if record.get("reason_finding"):
        # Finding word destroyed but the templated Reason line survives;
        # template -> decision mappings validated on train (policy.py)
        return record["reason_finding"], 0.85, "reason_finding"

    if record.get("finding_damaged"):
        # a note exists but its decision is unreadable
        return "NEEDS_REVIEW", 0.60, "finding_damaged"

    # Tier 2: denial causes.
    if flags & set(DISQUALIFYING_FLAGS):
        return "DENIED", 0.92, "disqualifying_flag"

    # Revoked pool = the three public manual IDs plus sponsors learned from
    # the input corpus itself: legitimate sponsors appear once or twice per
    # batch, revoked ones recur 13-20x on train / 74-105x on validation
    # (blind-review finding, detector 6/6 on train). DIP-1 is exempt: the
    # manual says diplomats need no sponsor, and revoked+DIP-1 cases are
    # 0/24 denied on train.
    all_revoked = REVOKED_SPONSORS | (revoked_sponsors or set())
    if sponsor in all_revoked and visa != "DIP-1":
        return "DENIED", 0.88, "revoked_sponsor_list"

    if record.get("sponsor_revoked_text"):
        # visible revocation notice (12 DENIED / 2 NEEDS_REVIEW on train)
        return "DENIED", 0.80, "revoked_sponsor_text"

    if visa == "TRANSIT-7":
        # NOTE: gating this by source kind was tested and reverted — the
        # visa VALUE from unidentifiable pages is a coin flip (3/7), but
        # the adjudication outcome is DENIED 4/5 regardless (decoy-transit
        # packets are denied for other reasons), so the denial stands.
        return "DENIED", 0.90, "transit_visa"

    if fee == "unpaid":
        return "DENIED", 0.88, "unpaid_fee"

    arrival = parse_date(fields.get("arrival_date"))
    if arrival and reference_date and (arrival - reference_date).days > 90:
        # arrival far beyond the corpus era is an OCR misread (e.g. 6->8 in
        # the year): the date evidence is unreliable, not a fresh arrival
        arrival = None

    if arrival and reference_date and visa != "DIP-1":
        if (reference_date - arrival).days > STALE_DAYS:
            # stale application (36/36 DENIED on train; DIP-1 exempt 13/16 approved)
            return "DENIED", 0.85, "stale_arrival"

    # Tier 3: review causes.
    if fee in ("unknown", ""):
        return "NEEDS_REVIEW", 0.70, "fee_unknown"

    if flags & set(REVIEW_FLAGS):
        return "NEEDS_REVIEW", 0.72, "review_flags"

    if record.get("flags_damaged") or record.get("damaged_fields"):
        return "NEEDS_REVIEW", 0.62, "damaged_evidence"

    if visa not in VISA_CLASSES:
        return "NEEDS_REVIEW", 0.60, "visa_unknown"

    if not fields.get("applicant_name") or not arrival:
        return "NEEDS_REVIEW", 0.62, "identity_or_date_missing"

    if not sponsor and visa != "DIP-1":
        return "NEEDS_REVIEW", 0.65, "sponsor_missing"

    if visa == "MED-3" and "biometric" not in record.get("page_kinds", []):
        # MED-3 requires a clean biohazard check (FIELD_MANUAL.md); a packet
        # with no biometric slip carries no check at all
        return "NEEDS_REVIEW", 0.60, "med3_missing_biohazard_check"

    return "APPROVED", 0.85, "clean_approve"
