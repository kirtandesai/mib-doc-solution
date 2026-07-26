#!/usr/bin/env python3
"""MIB Doc Challenge pipeline entrypoint.

Usage: solution.py <input_pdf_dir> <output_predictions_path>
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

from pipeline.adjudicate import adjudicate
from pipeline.extract import extract_packet

WORKERS = 4


def predict_one(pdf_path):
    pdf_path = Path(pdf_path)
    try:
        record = extract_packet(pdf_path)
    except Exception:
        return {
            "case_id": pdf_path.stem,
            "applicant_name": "unknown",
            "species_code": "unknown",
            "home_world": "unknown",
            "visa_class": "unknown",
            "sponsor_id": "SPN-0000",
            "arrival_date": "1900-01-01",
            "declared_purpose": "unknown",
            "risk_flags": "none",
            "fee_status": "unknown",
            "adjudication": "NEEDS_REVIEW",
            "confidence": 0.1,
        }

    decision, confidence = adjudicate(record)
    fields = record["fields"]
    flags = record["flags"]
    return {
        "case_id": record["case_id"] or pdf_path.stem,
        "applicant_name": fields.get("applicant_name") or "unknown",
        "species_code": fields.get("species_code") or "unknown",
        "home_world": fields.get("home_world") or "unknown",
        "visa_class": fields.get("visa_class") or "unknown",
        "sponsor_id": fields.get("sponsor_id") or "SPN-0000",
        "arrival_date": fields.get("arrival_date") or "1900-01-01",
        "declared_purpose": fields.get("declared_purpose") or "unknown",
        "risk_flags": "|".join(sorted(flags)) if flags else "none",
        "fee_status": fields.get("fee_status") or "unknown",
        "adjudication": decision,
        "confidence": confidence,
    }


def main(input_dir, output_path):
    pdfs = sorted(Path(input_dir).glob("*.pdf"))
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with Pool(WORKERS) as pool:
        predictions = pool.map(predict_one, pdfs)

    with open(output, "w") as f:
        for pred in predictions:
            f.write(json.dumps(pred, sort_keys=True) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: solution.py <input_pdf_dir> <output_path>")
    main(sys.argv[1], sys.argv[2])
