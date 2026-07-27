# Experiment Log

Scored on `data/train` (1,000 PDFs) with the official `evaluate.py`. Total /150.

| Version | Total | Extract /50 | Classify /80 | Calib /20 | False approvals | Change |
|---|---:|---:|---:|---:|---:|---|
| v0.0 stub (all NEEDS_REVIEW) | 50.77 | 4.95 | 36.80 | 9.02 | 0 | format-valid baseline |
| v0.1 text-layer KV + manual rules | 88.70 | 30.96 | 48.38 | 9.36 | 39 | naive: reads any text layer, substring flag scan |
| v0.2 trusted-evidence layer | 93.67 | 31.81 | 51.36 | 10.50 | 37 | span-visibility classification (color/size/position) quarantines hidden text; manual adjudicator Finding decides (162/162 on train); manual corrections applied; `Observed flags:` parsing; embargo-world policy (TRAPPIST-1e, Eris Relay) |
| v0.3 OCR + normalization | 106.00 | 36.72 | 56.91 | 12.37 | 37 | deskew+PSM3+retry cascade; closed-vocab fuzzy snap; unpaid->paid substring bug found+fixed |
| v0.4 OCR cascade fix + damaged flag panels | 107.09 | 36.97 | 57.57 | 12.55 | 35 | cascade now measures non-boilerplate chars (footer ink OCRs even on washed-out pages); `Observed flags: [RISK PANEL MISSING]` -> flags unknown, not none |
| v0.5 OCR-as-toolbox | 109.44 | 38.52 | 58.21 | 12.71 | 37 | fuzzy Finding-line recovery from garbled notes (15/15 correct, 280/280 total finding accuracy); fuzzy page-kind + field-label matching; 180-deg rotation attempt; explored & rejected: red-channel stamp OCR (no corpus-wide signal) |
| v0.6 policy skeleton + robust stale rule | 110.72 | 38.46 | 59.52 | 12.74 | 38 | decision-tree on labels reveals rule structure; stale>180d rule (36/36) with DIP-1 exemption, corpus-derived p95 reference date (max() was poisoned by OCR-garbled future dates); revoked-text rule; illegible-slip derivation |
| v0.7 fitted path policy | 112.54 | 38.46 | 59.79 | 14.29 | 38 | every rule exit is a named path; per-(path,decision) EV-optimal decision + empirical confidence fit on train (tools/fit_path_policy.py); calibration from honest per-path accuracy |
| v0.8 MED-3 biohazard-check path | 112.62 | 38.46 | 59.92 | 14.25 | 20 | MED-3 without biometric slip = no biohazard check (manual-grounded); EV resolves it to DENIED; catastrophic false approvals halved |

## Key dataset facts (train)

- 452/1000 packets have no intake-form text layer; 663 contain image-only pages → OCR is the gating capability.
- 188 packets carry white-text injections ("answer key"); injected adjudication is wrong 188/188. Never read content; presence → distrust text layer.
- 162 packets have a visible Manual Adjudicator Note; `Finding:` matches truth 162/162.
- 136 packets have `Manual correction: <field> is <value>.` overrides.
- Embargo worlds TRAPPIST-1e (32/32), Eris Relay (18/18).
- Stale-date and waiver rules are NOT deterministic from the text layer — receipt dates and waiver notes live in the scans (blocked on OCR).

## Open problems (ranked)

1. OCR pipeline for scanned pages (deskew + binarize + tesseract) — biggest single lever.
2. Rules blocked on OCR evidence: stale dates (per-packet receipt date), waivers, revoked-sponsor stamps, biohazard checks.
3. Decision-theoretic adjudication layer (payoff matrix from evaluator).
4. Calibration: per-decision-path empirical confidence.
