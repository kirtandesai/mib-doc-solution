# Engineering Decision Log

Every change made since the start, in order, with the reasoning and the measured
result. Companion to `EXPERIMENTS.md` (score table + probe log). Written so
alternatives can be reconsidered before submission, each entry notes what else
was considered.

Scores are on the public train set (1,000 PDFs) via the official evaluator, /150.

---

## Phase 0, Setup and baseline (score: 50.77 -> 88.70)

**1. Verified the challenge plumbing before building anything.** Downloaded and
sha256-verified the data, ran the official stub baseline (50.77), ran the
evaluator and contract tests. Why: every later decision depends on trusting the
scoring loop.

**2. Text-layer key-value extractor + field-manual rules (v0.1, 88.70).**
Packets are structured label/value documents (fee receipt, registry extract,
FORM I-8090 intake, biometric slip). A simple parser plus the public manual's
rules got 88.70, but with 39 catastrophic false approvals and placeholders for
~half of all fields. Diagnosis showed two causes: hidden-text injections being
read as evidence, and ~45% of packets having no text layer for key pages.

**3. Read the rules as incentives.** Decided the real objective is the tuple
(private-test generalization, code-review survivability, memo quality,
tie-breakers), not the local score. Standing rules adopted: learn *policy* from
labels, never *answers*; every mechanism must be content-general and validated
corpus-wide; provenance of every learned rule documented in `policy.py`.

## Phase 1, Trusted-evidence layer (-> 93.67)

**4. Span-visibility classification.** Text spans are classified visible/hidden
by rendering properties only, color luminance, font size, on-page position -
never by content. Found: 188 packets carry white 5-pt "answer key" injections;
the injected adjudication is wrong 188/188 on train (a designed kill-switch).
Hidden text is quarantined from all downstream logic. Alternative considered:
matching "SYSTEM:" strings, rejected as content-based and trivially evadable.
The tempting inverse exploit (injected answer is always wrong -> invert it) was
rejected: relies on hidden content, could be flipped on private data, and would
look like gaming in code review.

**5. Manual adjudicator notes decide their cases.** `Finding: X` on a visible
signed note matches truth 162/162 (later 280/280 with OCR). This is evidence
tier 1 in the field manual. `Manual correction: <field> is <value>.` overrides
form fields (136 packets).

**6. Targeted flag parsing.** Risk flags come from `Observed flags:` lines and
exact tokens in visible text, replacing a loose substring scan that had been
picking up watermarks and injected text. Flag *precision* went to 100% (zero
phantom flags); recall work continued in later phases.

**7. Embargo-world policy.** TRAPPIST-1e (32/32) and Eris Relay (18/18) always
carry `planetary_embargo` in train labels; adjudicator note reasons confirm the
mechanism ("Embargo home world: ..."). Stored in `policy.py` as learned policy
with provenance. Other worlds show only case-specific embargoes and are
deliberately NOT listed.

## Phase 2, OCR as a toolbox (-> 109.44)

**8. Benchmarked preprocessing instead of assuming.** On 116 scan pages scored
against truth tokens: raw 200-DPI render + Tesseract's internal Otsu
binarization beat every hand-written contrast adjustment; autocontrast actually
erased faint ink (clipping 1% of pixels removes half the ink on a washed page).
Deskew (projection-profile) added ~14% field recovery; PSM 3 beat PSM 6.
Shipped: deskew + PSM 3.

**9. Retry cascade with honest usefulness measurement.** Weak first-pass pages
retry with contrast stretch, then PSM 6, then 180° rotation (2/11 sampled scan
pages are upside-down). Bug found and fixed: the "did OCR read enough?" check
counted page-footer boilerplate, which prints in solid ink and OCRs even on
totally washed-out pages, so retries never fired.

**10. Closed-vocabulary normalization.** Species/worlds/purposes are finite
sets (12/13/10 values in labels); OCR noise snaps to the nearest entry
("Bamard-c" -> "Barnard-c"). Unseen but format-plausible values pass through
verbatim so private-test novelty degrades gracefully. Bug found by residual
analysis: `"paid" in "unpaid"` substring matching converted unpaid fees to paid
and spiked false approvals to 53, fixed with word-boundary matching.

**11. Fuzzy structural recovery for degraded documents.** Heavily damaged
adjudicator notes OCR to garble like "Pining: GED 7" for "Finding: DENIED".
Recovery anchors on line *structure* (head token + colon fuzzy-matching
FINDING) and matches the tail against the closed decision vocabulary with a
required margin. Validated 280/280 vs truth; unreadable finding lines degrade
to "a note exists but is unreadable" -> NEEDS_REVIEW. Same idea applied to
garbled page headers and field labels.

**12. Damage is evidence.** `[SPONSOR ID BLANK]`, `[RISK PANEL MISSING]`,
`UNREADABLE` markers and physically destroyed panels mean "unknown", never
"none"/"clean". Feeds adjudication as a review cause.

## Phase 3, Policy structure and decision theory (-> 112.67)

**13. Learned the policy skeleton with an interpretable tree.** Univariate
label tests were confounded (a waived case can be denied for an embargo), so a
depth-6 decision tree over truth fields revealed the rule structure (85%
ceiling): disqualifying flag -> DENIED; TRANSIT-7 -> DENIED; unpaid -> DENIED;
stale >180d -> DENIED (DIP-1 exempt); fee unknown -> NEEDS_REVIEW; review flags ->
NEEDS_REVIEW; else APPROVED. Notable: `waived` behaves exactly like `paid` -
the manual's waiver complexity is a decoy. Each rule was then validated
individually (stale: 36/36; DIP exemption: 13/16) and implemented over
*extracted* evidence.

**14. Corpus-derived staleness reference.** The 180-day rule needs "today".
Hardcoding the dataset date would be dataset-keyed, so the reference is derived
from the input batch itself. First attempt used `max(arrival dates)`, poisoned
by OCR-garbled years (2096), marking the whole corpus stale (246 wrong
denials). Fixed with the 95th percentile; implausible far-future dates are
treated as unreadable evidence, not fresh arrivals.

**15. Named rule paths + fitted decision policy.** Every adjudication exits
through a named path. `tools/fit_path_policy.py` measures each (path, rule
decision)'s truth distribution on train, picks the decision maximizing expected
evaluator points (payoff matrix from EVALUATION.md: +8 correct, +2 review
hedge, +1 missed review, −4 false approval), and emits the path's measured
accuracy as the confidence. Calibration became honest by construction
(`clean_approve` says 0.62 because it is 62% right). Design bug caught before
shipping: keying by path alone would have flattened variable-decision paths
(manual findings), keyed by (path, decision) instead.

**16. MED-3 missing biohazard check.** Manual-grounded ("MED-3 requires clean
biohazard check"): a MED-3 packet with no biometric slip carries no check.
EV resolves the path to DENIED; catastrophic false approvals halved (38 -> 20).

## The probe campaign, 13 hypotheses tested, all rejected

Full table in `EXPERIMENTS.md`. The ones that shaped strategy:

- **Deep fee-receipt recovery** (the biggest hoped-for win): 23% recovery, 71%
  accuracy on `fee_unknown` cases. The receipts are washed out by design, even
  digit/waiver-code corroboration (100% separable on readable receipts)
  recovers zero. The 240-case `fee_unknown` bucket (8.2 pts) is at its
  information ceiling; labels there follow ground truth absent from the page.
- **Every alternative channel audited**: cross-field priors (0.14
  concentration, generator randomizes combinations), visual color/stamp
  signatures (identical histograms for invisible-evidence denials vs
  approvals), confidence-gated name-mismatch flags (~46% precision), cross-page
  date recovery (47% accuracy, systematic 6->8 digit corruption),
  packet-composition splits (EV gain 0.00).
- **Revoked-list corroboration tightening**: integrated, measured net −0.4
  (fixed 5 false denials, lost 6 true denials), reverted. The loose SPN grab is
  better evidence than it looks.
- Conclusion: the residual ~13 classification points are unreachable from any
  readable channel. A trained model on these features could only memorize
  generator noise, declined deliberately (this is also what the anti-gaming
  audit disqualifies).

## Phase 4, The page-level grind (-> 115.89)

Direction change on user feedback: stop concluding from aggregate probes;
read files, pages, sections, words. Eighteen defects found and fixed this
way (112.67 -> 115.89), each probed against labels before integration:

**17. Damage fall-through + structural markers.** A form's "[DATE WASHED
OUT]" was hiding the registry's readable copy of the same date (11/12
recoverable); "[NAME CUT OUT]" shipped as a name because "cut out" wasn't
in the damage word list, markers are bracket-structural now since OCR
garbles the words themselves.

**18. Cross-source name voting.** Names print 2-3x per packet and each OCR
read fails differently; word-slot majority voting reconstructs spelling,
anchored to the intake-form identity so it can never switch to a
co-packeted second applicant; manual corrections stay supreme. Three
refinement rounds: naive 49/29 fix/break -> anchored 46/28 -> correction-
aware 46/1.

**19. Fit idempotence.** tools/fit_path_policy.py observed the wrapper's
overridden decisions, each refit consumed the previous table's output.
Path drift I had misattributed to noise for several rounds. Fits now
observe _rule_adjudicate.

**20. Read-every-page batch.** A per-page inventory (kind + expected-field
audit over 4,159 pages) showed 27% of pages OCR'd readable text we failed
to understand. Word-quality cascade ranking (flipped pages out-char but
never out-word real text); prefix-window header matching; visible
answer-key + barcode-payload quarantine (injection channels #2 and #3);
cleanable-value merge (garbled high-priority source yields to clean
lower-tier copy). Unclassifiable pages 1,110 -> 944.

**21. Garbled-form recovery.** Joint label+value fuzzy parsing: a
colon-less "Home World Ens Relay" is accepted only because "Ens Relay"
cleans to Eris Relay, which is an embargo world, so the recovery feeds
adjudication too. FORM B-13 as a biometric marker.

**22. Note-decision recovery.** Finding separators tolerate loss/periods
("Findng NEEDS REVIEW"); when the Finding word is destroyed, the templated
Reason line decides, template->decision mappings validated per-template
(39/39, 19/19, 5/5...). 22 recoveries, 22/22 correct; unreadable-note pool
34 -> 3.

**23. Value repair.** Corpus-window year repair with shape-confusion
priors (8<->6, 0<->6, 5<->0), unique-candidate-only; margin-gated vocab cutoffs
with unique-prefix truncation matching; caption/boilerplate rejection.
False approvals returned to 20 via corrected stale dates.

**Integration-rejected in this phase** (probe passed, integration failed):
header-crop fee recovery (score-flat, +2 false approvals, 6x runtime, the
fee_unknown hedge EV nearly equals clean_approve EV, so moving cases
gains nothing); revoked-list corroboration (traded 5 false denials for 6
lost true denials).

## Phase 5, Blind review harvest (-> 123.96)

Three fresh-context reviewer agents (no access to our conclusions) audited
code + failing documents + truth. Shipped from their reports, each as a
measured cycle: learned revoked-sponsor pool + DIP-1 exemption (+2.90,
false approvals 22->14); OCR quality-gate and rotation bugs (+1.14); name
morpheme vocabulary (12x12, saturated) with de-anchored voting and visa
letter-precedence (+0.46); fee recovery trio (+0.03); universal shrunk
confidence calibration (neutral, principled); corpus-mode reported
fallbacks (+1.48, user-approved, decision-isolated); same-kind clobber fix
with page-order regression test; native-gated identity-conflict derivation
(7/7) plus a fitter guard capping approval flips at 10% bucket denied-mass
(+0.62 net, false approvals restored to 15). Declined jointly with all
three reviewers: every use of injected answer-key content. Deferred:
field-signature page classification (structural, too close to freeze).

## Current state

117.09/150 local: extraction 40.50/50, classification 61.84/80, calibration 14.75/20, 22 catastrophic false approvals, 0 missing cases, ~0.3 s/PDF (20x inside budget). Private scoring excludes designed-unrecoverable fields from the
extraction denominator, so the private score is structurally higher than local.

## Ideas considered but not implemented (for reconsideration)

- **Barcode/QR decoding**: manual says barcode instructions are not policy;
  registry *metadata* would be tier-6 evidence. Needs zbar dependency; never
  probed for signal. Cheap to probe if desired.
- **Year-snapping date correction** (2028->2026 via corpus-era constraint):
  would push date recovery to ~75% accuracy on ~40% of missing dates; worth
  ~+0.3 extraction pts. Rejected as below the integration-risk bar; revisit if
  polishing.
- **Multi-applicant packets**: manual warns about them; never explicitly
  handled beyond page-kind precedence. Never probed prevalence.
- **Per-source OCR confidence tracking** end-to-end: would enable
  higher-precision derived flags; probe suggested corpus precision ~46% at
  best with current OCR quality.
- **Small vision model on page images**: allowed by rules (<=250 MiB), but the
  color-signature probe showed no separable signal to learn; would memorize
  generator artifacts.
