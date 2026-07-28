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
| v0.9 page-grind fixes | 112.87 | 38.51 | 60.15 | 14.21 | 23 | damage-marker fall-through (form '[DATE WASHED OUT]' no longer hides registry's readable date); structural bracket-marker detection ('[NAME CUT OUT]' leaked as a name); EV margin actually enforced |
| v1.0 name voting + fit idempotence | 113.44 | 38.75 | 60.31 | 14.37 | 23 | cross-source word-slot majority voting for names, anchored to form identity (46 fixes / 1 break); fixed fit self-reference (fit observed post-override decisions, causing drift between refits) |
| v1.1 read-every-page batch | 113.46 | 38.81 | 60.26 | 14.38 | 22 | page inventory found 1,110 unclassifiable pages (27%): word-quality OCR gate (flipped pages out-char but never out-word real text); prefix-window page-kind matching; visible answer-key quarantine for flags; cleanable-value merge (garbled high-priority source yields to clean lower-tier copy) |
| v1.2 garbled-form recovery | 114.25 | 39.21 | 60.64 | 14.41 | 23 | joint label+value fuzzy parsing (colon-less 'Home World Ens Relay' accepted only when value cleans -> embargo world recovered); FORM B-13 marker for degraded slips; fuzzy flag-line recovery shipped inert (threshold conservative) |
| v1.3 flag-line junk tolerance + barcode quarantine | 114.42 | 39.28 | 60.71 | 14.43 | 23 | fuzzy flag matcher now tolerates leading OCR junk ('(Observed flags: bichaxard_yed' -> biohazard_red); BARCODE PAYLOAD instruction lines quarantined — third injection channel (white text, visible answer keys, barcode payloads) all neutralized by the same instructions-are-not-evidence rule; phantom flags unchanged (15, all from slip-derivation, documented) |
| v1.4 note-decision recovery | 115.66 | 39.28 | 61.47 | 14.91 | 23 | finding matcher tolerates lost/period separators ('Findng NEEDS REVIEW'); when the Finding word is destroyed, the templated Reason line decides (policy.REASON_DECISIONS, validated per-template on train) — 22 recoveries, 22/22 correct; unreadable-note pool 34 -> 3 |
| v1.5 value-repair batch | 115.89 | 39.52 | 61.49 | 14.88 | 20 | corpus-window year repair with shape-confusion priors (8<->6, 0<->6, 5<->0; unique-candidate-only, refuses ambiguity); margin-gated lower vocab cutoffs + unique-prefix truncation matching (Luyt->Luyten-b, ALPHA_DF->ALPHA_DRACONIAN); caption/boilerplate junk stripped from values; false approvals back to 20 via corrected stale dates |
| v1.6 letter-first sponsor | 116.47 | 39.95 | 61.61 | 14.91 | 21 | cross-page probe with adjudication-aware metrics: form-vs-letter sponsor disagreements resolve letter-right 31/34, agreement 263/263 — per-field source priority prefers the attestation prose; transit source gate probed and reverted (probe metric mismatch: decoy-transit packets are denied regardless) |
| v1.7 attestation prose extraction | 117.14 | 40.49 | 61.90 | 14.75 | 22 | letters state purpose ('expected on Earth for field repair') and visa ('class MED-3 compliance') in prose — extracted with cleaner validation, filling the two largest recoverable missing-value pools (purpose 225, visa 192); unclassifiable pages 944 -> 894, biometric recognition 437 -> 486 |
| v1.8 sweep-closing garble fixes | 117.09 | 40.50 | 61.84 | 14.75 | 22 | sponsor letter-digit translation (SPNZ742->SPN-2742, SPI prefix); unique-prefix visa resolution (MED5->MED-3 — DIP/MED/TRANSIT have one class each); train-flat but generalization-positive: these garble families will lack redundant channels on private data. Page sweep complete: remaining 894 unclassifiable pages are 84% blank/noise; all mid-content families fixed or priced |
| v1.9 bold-ink native-image recovery (user-observed) | 117.30 | 40.62 | 61.97 | 14.71 | 22 | ink-bloated scans: page-render compositing fuses bold strokes into blobs; OCRing the embedded image at native resolution, 2x upscaled + MaxFilter(3) thinning, recovers the text (specimen went footer-only -> 5 fields); quality-gated to weak pages |
| v2.0 wide deskew (user-observed crooked scans) | 117.32 | 40.55 | 61.86 | 14.91 | 23 | skew census: ~2% of scan pages tilt beyond the old ±6° sweep (to ~20°); range widened to ±20° — train-neutral, private-set insurance for unknown scanner-tilt distributions |
| v2.1 learned revoked pool + DIP-1 exemption (blind review) | 120.22 | 40.55 | 64.33 | 15.34 | 14 | revoked sponsors are corpus-detectable by frequency (recur 13-20x train / 74-105x validation vs <=5 legit; detector 6/6); DIP-1 exempt per manual + 0/24 evidence; revoked path purity 0.68 -> 0.96; false approvals 22 -> 14 |
| v2.2 OCR quality-gate + rotation fixes (blind review) | 121.36 | 41.01 | 64.71 | 15.64 | 15 | footer words were inside DOMAIN_WORDS so a legible footer alone tripped the cascade early-exit (unit-asserted fixed); 90/270 rotation attempts added — sampled 7/113 scan pages were fully readable only when rotated |
| v2.3 name vocabulary + de-anchored voting + visa letter-priority (blind review) | 121.82 | 41.42 | 64.77 | 15.64 | 15 | names are a closed 12x12=144 morpheme vocabulary (verified saturated) — margin-gated snapping with ri<->n/rn<->m canonicalization; anchor filter removed (it inverted a 56:2 majority; per-source accuracy registry .858 > biometric .814 > form .776); letter wins visa conflicts 12/12 |
| v2.5 corpus-mode reported fallbacks (blind review, user-approved) | 123.33 | 42.93 | 64.77 | 15.63 | 15 | unreadable reported fields fall back to the batch's own modal values; adjudicator provably never consumes them (classification/calibration/FA bit-identical); disclosed in memo |
| v2.6 clobber fix + native-gated identity conflicts + approval denial cap | 123.96 | 43.00 | 65.19 | 15.76 | 15 | same-kind page clobber fixed (page-order determinism test added); form-vs-registry name disagreement on native packets -> identity_conflict (7/7); fitter may never flip a hedge into APPROVED while bucket denied-mass >10% — caught the MED-3 path flipping onto 11 false approvals for +0.15 EV |

## Key dataset facts (train)

- 452/1000 packets have no intake-form text layer; 663 contain image-only pages → OCR is the gating capability.
- 188 packets carry white-text injections ("answer key"); injected adjudication is wrong 188/188. Never read content; presence → distrust text layer.
- 162 packets have a visible Manual Adjudicator Note; `Finding:` matches truth 162/162.
- 136 packets have `Manual correction: <field> is <value>.` overrides.
- Embargo worlds TRAPPIST-1e (32/32), Eris Relay (18/18).
- Stale-date and waiver rules are NOT deterministic from the text layer — receipt dates and waiver notes live in the scans (blocked on OCR).

## Hypothesis probe log (tested before integrating; most rejected)

| Probe | Verdict | Evidence |
|---|---|---|
| Deep fee-receipt recovery (multi-variant high-DPI OCR) | rejected | 23% recovery, 71% accuracy on 60 fee_unknown cases; would create false approvals |
| Amount/waiver-code corroboration on washed receipts | rejected | perfect on readable receipts (297/297, 106/106); recovers 0 washed ones |
| fee_unknown sub-splits (receipt-visible, hidden-text, visa, pages) | rejected | every sub-split within ±0.1 EV of blanket hedge |
| Purpose -> visa inference | rejected | 25-35% concentration, uniform |
| Missing-biometric-slip -> illegible flag | rejected | <=41% precision at flag level |
| Destroyed-page -> clean_approve path split | rejected | EV gain 0.00 |
| Red-channel stamp OCR | rejected | no corpus-wide signal |
| Confidence-gated identity_conflict (image_to_data) | rejected | recall 11/42, corpus precision ~46% |
| sponsor_mismatch forensics | rejected | 21/34 cases have no letter visible; no foreign IDs; flag not grounded in visible evidence |
| Cross-page date recovery | rejected | 20% recovery at 47% accuracy (systematic 6->8 digit corruption) |
| Cross-field priors (species<->world) | rejected | 0.14 concentration, randomized by generator |
| Color/stamp signatures on invisible-evidence denials | rejected | color histograms identical between denied and approved (1104 vs 915 red px) |
| Header-crop fee recovery (page-triage plan; user-proposed architecture) | rejected after integration | probe: 9/60 @ 8/9 precision — but integrated: score flat (112.66), +2 false approvals, 6x runtime; fee_unknown hedge EV (4.53) ~= clean_approve EV (4.67) so recovered cases move without gain |
| Staggered-line strip realignment | rejected | left-margin variance is layout, not displacement; 1 improved vs 8 worsened |
| SAMPLE DENIAL watermark correlation (user-observed) | rejected | presence in error sets matches base rates (FA 18% vs TA 15%; FD 11% vs TD 20%); accuracy on watermarked packets slightly HIGHER (77% vs 73%); purpose x adjudication flat (35-50% across all ten) — the stamp is uniform noise, exactly as the manual claims |
| Bold-family escalations (reviewer exercise): LANCZOS/denoise/adaptive thinning; whole-line label+vocab template matching | rejected | preprocessing variants flat; template matching returned a WRONG species at 0.01 margin — severe-bold glyphs are destroyed at source resolution; v1.9 captured the recoverable mild band. Remaining escalation: glyph-image template matching (future work) |
| Revoked-list corroboration tightening | rejected after test | fixed 5 false denials but lost 6 true denials; net -0.4 (reverted) |

Conclusion: the residual classification gap (~13 pts local) is confirmed unreachable across every readable channel — text layer, OCR variants, page composition, color. The labels there follow generator ground truth absent from the page. Local plateau ~112.7; private scoring excludes unrecoverable fields from the extraction denominator, so the private score is structurally higher.

## Open problems (current, ranked by expected value x confidence)

All four items from the original v0.2 list (OCR pipeline, OCR-blocked rules,
decision-theory layer, path calibration) are done. What genuinely remains:

| Idea | Est. local jump | Confidence w/o testing | Probe cost |
|---|---|---|---|
| Name-cleaning polish (120 wrong-but-nonempty names, OCR noise) | +0.3-0.8 ext | ~60% | low (cache diff) |
| Year-snapping date correction (probe: ~40% recovery @ ~75% after snap) | +0.2-0.4 ext | ~80% (probed) | already probed |
| Barcode/QR decoding (registry metadata, tier-6 evidence) | 0-2 ext | ~30% | low (pyzbar on sample) |
| visa_unknown deep recovery (27 cases, 1.2 pts at stake) | +0.2-0.5 | ~40% | medium |
| Multi-applicant name selection | 0-0.5 | ~35% | low (prevalence count) |
| Spatial (word-box) parser fallback | ~0 local; private-risk insurance | n/a | medium |
| Render-diff visibility check | ~0 local; robustness insurance | n/a | medium |

Historical base rate from the probe campaign: 13 hypotheses tested, ~1 survived
integration. Estimates above are priors, not results.
