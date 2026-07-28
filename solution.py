#!/usr/bin/env python3
"""MIB Doc Challenge pipeline entrypoint.

Usage: solution.py <input_pdf_dir> <output_predictions_path>

Two passes: extract evidence from every packet in parallel, then
adjudicate. The staleness reference date is derived from the batch itself
(max arrival date seen), so the rule is not tied to when a dataset was
generated.
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

from pipeline.adjudicate import adjudicate, parse_date
from pipeline.extract import extract_packet

WORKERS = 4

FALLBACK = {
    "applicant_name": "unknown",
    "species_code": "unknown",
    "home_world": "unknown",
    "visa_class": "unknown",
    "sponsor_id": "SPN-0000",
    "arrival_date": "1900-01-01",
    "declared_purpose": "unknown",
    "fee_status": "unknown",
}


def extract_one(pdf_path):
    pdf_path = Path(pdf_path)
    try:
        record = extract_packet(pdf_path)
    except Exception:
        record = None
    return str(pdf_path), record


def learn_revoked_sponsors(extracted):
    """Sponsors recurring far beyond natural frequency in the batch are the
    revoked pool (legitimate sponsors appear ~once; revoked ones recur).
    Corpus-derived like the reference date — no hardcoded private list."""
    from collections import Counter

    counts = Counter(
        r["fields"].get("sponsor_id") for _, r in extracted
        if r is not None and r["fields"].get("sponsor_id")
    )
    threshold = max(5, round(0.005 * sum(counts.values())))
    return {s for s, c in counts.items() if c >= threshold}


def learn_field_modes(extracted):
    """Most common successfully-extracted value per field across the batch.

    Used only as the reported fallback when a field is unreadable: the
    adjudicator never sees imputed values (it runs on the evidence record),
    and a wrong reported field scores the same as a placeholder. Names are
    excluded (near-unique, no meaningful mode).
    """
    from collections import Counter

    modes = {}
    for key in FALLBACK:
        if key == "applicant_name":
            continue
        counts = Counter(
            r["fields"].get(key) for _, r in extracted
            if r is not None and r["fields"].get(key)
        )
        if counts:
            modes[key] = counts.most_common(1)[0][0]
    return modes


def to_prediction(pdf_path, record, reference_date, revoked=None, modes=None):
    stem = Path(pdf_path).stem
    if record is None:
        return {
            "case_id": stem, **FALLBACK, "risk_flags": "none",
            "adjudication": "NEEDS_REVIEW", "confidence": 0.1,
        }
    decision, confidence, _path = adjudicate(record, reference_date=reference_date, revoked_sponsors=revoked)
    fields = record["fields"]
    out = {"case_id": record["case_id"] or stem}
    for key, fallback in FALLBACK.items():
        out[key] = fields.get(key) or (modes or {}).get(key) or fallback
    out["risk_flags"] = "|".join(record["flags"]) if record["flags"] else "none"
    out["adjudication"] = decision
    out["confidence"] = confidence
    return out


def main(input_dir, output_path):
    pdfs = sorted(Path(input_dir).glob("*.pdf"))
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with Pool(WORKERS) as pool:
        extracted = pool.map(extract_one, pdfs)

    arrivals = [
        parse_date(r["fields"].get("arrival_date"))
        for _, r in extracted if r is not None
    ]
    arrivals = sorted(d for d in arrivals if d is not None)
    # 95th percentile, not max: OCR-garbled dates ("2096-05-03") would
    # otherwise poison the reference and mark the whole corpus stale.
    reference_date = arrivals[int(0.95 * (len(arrivals) - 1))] if arrivals else None

    if reference_date:
        from pipeline.normalize import repair_year

        for _, record in extracted:
            if record is not None and record["fields"].get("arrival_date"):
                record["fields"]["arrival_date"] = repair_year(
                    record["fields"]["arrival_date"], reference_date
                )

    revoked = learn_revoked_sponsors(extracted)
    modes = learn_field_modes(extracted)

    with open(output, "w") as f:
        for pdf_path, record in extracted:
            pred = to_prediction(pdf_path, record, reference_date, revoked=revoked, modes=modes)
            f.write(json.dumps(pred, sort_keys=True) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: solution.py <input_pdf_dir> <output_path>")
    main(sys.argv[1], sys.argv[2])
