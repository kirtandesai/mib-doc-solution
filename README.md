# MIB Doc Challenge — Solution

Offline document-processing pipeline for the [MIB Doc Challenge](https://github.com/8090-inc/mib-doc-challenge): extracts applicant records from PDF case packets and adjudicates each case as `APPROVED`, `DENIED`, or `NEEDS_REVIEW`.

## Architecture

- `solution.py` — entrypoint; fans PDFs across 4 workers, writes `predictions.jsonl`.
- `pipeline/extract.py` — per-packet evidence extraction (text layer now; OCR fallback planned).
- `pipeline/adjudicate.py` — MIB Field Manual policy rules.

## Build and run

```bash
docker build -t mib-submission .
docker run --rm --network none \
  --mount type=bind,src=/path/to/pdfs,dst=/input,readonly \
  --mount type=bind,src=/path/to/out,dst=/output \
  mib-submission /input /output/predictions.jsonl
```

## License and attribution

- This repository is licensed **AGPL-3.0** (required for compatibility with the
  [PyMuPDF](https://github.com/pymupdf/PyMuPDF) dependency, which is AGPL-3.0).
- `Dockerfile` and `run.sh` are derived from the MIT-licensed templates in the
  [8090-inc/mib-doc-challenge](https://github.com/8090-inc/mib-doc-challenge)
  repository (`Dockerfile.template`, `run.sh.template`, `examples/offline_baseline/`).
- Other runtime dependencies: Tesseract OCR and pytesseract (Apache-2.0), Pillow (HPND).
- Policy knowledge in `pipeline/policy.py` is either quoted from the public
  `FIELD_MANUAL.md` or inferred from the public training labels, as the challenge
  invites. Nothing is keyed to specific case IDs or files.

## Score locally

From the challenge repository checkout (with `data/` downloaded):

```bash
python3 scripts/evaluate.py \
  --truth data/train_labels.csv \
  --submission /path/to/out/predictions.jsonl \
  --output-json /tmp/mib-output/evaluation.json \
  --case-scores-jsonl /tmp/mib-output/case_scores.jsonl
```
