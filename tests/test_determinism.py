"""Extraction must not depend on page order (same-kind clobber regression).

Rebuilds a packet with pages reversed and asserts the extracted record's
fields are identical.
"""
import sys
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.extract import extract_packet  # noqa: E402


def test_page_order_invariance(tmp_path):
    src_pdf = Path(__file__).resolve().parent / "fixtures" / "sample.pdf"
    if not src_pdf.exists():
        import os
        candidates = sorted(Path(os.environ.get("MIB_TRAIN_DIR", "/nonexistent")).glob("*.pdf"))
        if not candidates:
            return  # no fixture available in this environment
        src_pdf = candidates[0]
    doc = fitz.open(src_pdf)
    rev = fitz.open()
    for i in reversed(range(len(doc))):
        rev.insert_pdf(doc, from_page=i, to_page=i)
    rev_path = tmp_path / "reversed.pdf"
    rev.save(rev_path)
    a = extract_packet(src_pdf)
    b = extract_packet(rev_path)
    assert a["fields"] == b["fields"], (a["fields"], b["fields"])
