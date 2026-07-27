# Technical Memo — MIB Doc Challenge

**Solution repository:** (public repo link) · **Local train score: 112.7/150**
(extraction 38.5/50, classification 59.5/80, calibration 14.3/20, 20
catastrophic false approvals, 0 missing cases, ~0.3 s/PDF on 4 vCPU — 20×
inside the runtime budget).

## Approach

The pipeline is organized around a single idea: **evidence provenance decides
everything**. Three layers:

**1. Trust layer.** Text spans are classified visible/hidden by rendering
properties (color luminance, font size, position) — never by content. The white
5-pt "answer key" injections (188/1000 train packets) are quarantined from all
downstream logic; we verified their injected adjudication is wrong 188/188, so
following them is a designed kill-switch. We also considered and rejected the
inverse exploit (always-wrong ⇒ invert for free answers): it depends on hidden
content and doesn't generalize. Injection presence is used only as a signal
that the text layer is untrusted, forcing OCR of the visible pixels.

**2. Evidence extraction as a toolbox.** Pages whose visible text layer is
near-empty are scans: rendered and read by Tesseract with a benchmarked
configuration (deskew + PSM 3 won a 5-variant benchmark scored against truth
tokens; our hand-rolled binarization *lost* to Tesseract's own Otsu, and
autocontrast erased faint ink). A retry cascade (contrast stretch → PSM 6 →
180° rotation) fires only when a pass reads little beyond footer boilerplate.
OCR noise is snapped to closed vocabularies (species/worlds/purposes are finite
sets), with format-plausible unseen values passing through so novel private
values degrade gracefully. Degraded adjudicator notes ("Pining: GED 7") are
recovered by structural fuzzy matching against the three-decision vocabulary
with a required margin — 280/280 correct on train; unreadable finding lines
degrade to "note exists but unreadable → NEEDS_REVIEW". Damage markers
(`[RISK PANEL MISSING]`) mean *unknown*, never *clean*.

**3. Policy + decision theory.** The hand rules implement the public field
manual plus structure inferred from labels (the manual is incomplete by
design — a depth-6 decision tree over label fields recovered the skeleton:
notably, staleness >180 days denies with a DIP-1 exemption, and `waived`
behaves exactly like `paid`). The staleness reference date is derived from the
input corpus itself (95th percentile of arrivals — `max()` was poisoned by
OCR-garbled years), never hardcoded. Every adjudication exits through a named
rule path; a fitted table maps each (path, decision) to the decision that
maximizes expected evaluator points under the published payoff matrix, and
emits the path's measured accuracy as the confidence. Calibration is therefore
honest by construction: our `clean_approve` path says 0.62 because it is 62%
right. The −4 false-approval asymmetry is treated as the operational risk
statement it is: our catastrophic false-approval count is 20/1000, achieved by
evidence rules (e.g., MED-3 with no biometric slip has no biohazard check ⇒
review/deny), not by blanket hedging.

All label-derived knowledge lives in `policy.py`/`policy_paths.py` with
documented supporting evidence — policy-level generalizations only, nothing
keyed to a case, file, or dataset date. The fitting script is in the repo.

## Failure modes (measured, not guessed)

We ran a 13-hypothesis probe campaign (full table in `EXPERIMENTS.md`); the
central finding is that the residual error is **information-theoretically
capped, by design**. The `fee_unknown` path (240 train cases) is our largest
loss: deep multi-variant OCR recovers fee words on only 23% of them at 71%
accuracy, digit/waiver-code corroboration (100% separable on readable receipts)
recovers zero, and no other extractable feature splits the bucket (every
sub-split within ±0.1 EV). The labels there follow ground truth that is not on
the page. The same audit covered cross-field priors (generator randomizes
combinations), color/stamp signatures (identical histograms), name-mismatch
detection (~46% precision under OCR noise), and date recovery (systematic 6→8
digit corruption). We declined to train models on these residuals: with no
measurable signal, a model would memorize generator artifacts — exactly what
the anti-gaming audit should catch. Remaining known weaknesses: flags grounded
outside visible evidence (`memory_tampering`, most `sponsor_mismatch`) are
unrecoverable; our conservative handling routes them to review or eats the
loss rather than guessing approvals.

## With another week

(1) Per-word OCR confidence threaded end-to-end — the single upgrade that would
raise derived-flag precision (identity/sponsor mismatch) past the shipping bar
and sharpen per-case confidence beyond per-path accuracy. (2) A render-diff
visibility check (rasterize with and without each text object) to replace the
luminance heuristic — robust to dark backgrounds and colored-text injections.
(3) Year-snapping date correction against the corpus era (~75% accuracy on
recoverable missing dates). (4) A layout-agnostic second parser pass (spatial
key-value association from word boxes) as insurance against private-test layout
variants that break line-order parsing.
