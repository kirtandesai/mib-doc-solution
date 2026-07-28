"""Field extraction from a single MIB case packet PDF.

Trust model: evidence is only usable if a human looking at the printed page
could see it. Text spans are classified by rendering properties (color
luminance, position, size) — never by content — into visible vs hidden.
Hidden text (white-on-white injections, off-page text, micro-fonts) is
quarantined: it is recorded for diagnostics but never feeds field values,
risk flags, or adjudication.
"""
from __future__ import annotations

import re

import fitz  # PyMuPDF

DISQUALIFYING_FLAGS = [
    "memory_tampering",
    "planetary_embargo",
    "active_warrant",
    "biohazard_red",
]
REVIEW_FLAGS = [
    "identity_conflict",
    "sponsor_mismatch",
    "illegible_biometrics",
    "rescinded_denial",
]
ALL_FLAGS = DISQUALIFYING_FLAGS + REVIEW_FLAGS

CASE_ID_RE = re.compile(r"MIB-\d{6}")
SPONSOR_RE = re.compile(r"SPN-\d{4}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Label -> output field, in "label line followed by value line" layout.
FIELD_LABELS = {
    "Applicant": "applicant_name",
    "Registry Name": "applicant_name",
    "Species Code": "species_code",
    "Species Match": "species_code",
    "Home World": "home_world",
    "Visa Class": "visa_class",
    "Sponsor ID": "sponsor_id",
    "Arrival Date": "arrival_date",
    "Declared Purpose": "declared_purpose",
    "Fee Status": "fee_status",
}

# Trusted-evidence precedence for the same field seen on multiple pages
# (FIELD_MANUAL.md): manual note > intake form > biometric slip > sponsor
# attestation > registry extract. Corrections are applied on top.
PAGE_KINDS = [
    ("Manual Adjudicator Note", "manual_note"),
    ("FORM I-8090", "intake_form"),
    ("Biometric Scan Slip", "biometric"),
    ("FORM B-13", "biometric"),
    ("Sponsor Attestation", "sponsor_letter"),
    ("Sponsor Letter", "sponsor_letter"),
    ("Planetary Registry Extract", "registry"),
    ("Fee Receipt", "fee_receipt"),
]
KIND_PRIORITY = ["intake_form", "biometric", "sponsor_letter", "registry", "fee_receipt", "other"]
# Per-field overrides: when form and letter disagree on the sponsor, the
# letter is right 31/34 on train (the attestation prose survives
# degradation better than the form's field box).
FIELD_KIND_PRIORITY = {
    "sponsor_id": ["sponsor_letter", "intake_form", "biometric", "registry", "fee_receipt", "other"],
    # per-source name accuracy on train: registry .858, biometric .814,
    # form .776, letter .435 (blind review; form-vs-unanimous head-to-head 2:56)
    "applicant_name": ["registry", "biometric", "intake_form", "sponsor_letter", "fee_receipt", "other"],
    # letter states the visa it sponsors; letter-vs-form conflicts are
    # letter-right 12/12 on train (blind review)
    "visa_class": ["sponsor_letter", "intake_form", "biometric", "registry", "fee_receipt", "other"],
}
ATTESTS_SPONSOR_RE = re.compile(r"Sponsor\s+(SPN[-.\s]?\d{4})\s+attests", re.I)
ATTESTS_PURPOSE_RE = re.compile(r"expected\s+on\s+Earth\s+for\s+([a-z][a-z ]{2,30}?)[.\n]", re.I)
ATTESTS_VISA_RE = re.compile(r"class\s+([A-Z]{2,7}\s?-?\s?\d)\s+compliance", re.I)

MIN_VISIBLE_LUMINANCE = 0.90  # spans lighter than this on white paper are invisible
MIN_VISIBLE_FONT_SIZE = 4.0

CORRECTION_RE = re.compile(
    r"Manual correction:\s*"
    r"(?:(applicant|sponsor)\s+is\s+(.+?)|(fee status|visa class)\s+is\s+(.+?))\s*\.",
    re.I,
)
CORRECTION_FIELD = {
    "applicant": "applicant_name",
    "sponsor": "sponsor_id",
    "fee status": "fee_status",
    "visa class": "visa_class",
}

FINDING_RE = re.compile(r"Finding:\s*(APPROVED|DENIED|NEEDS_REVIEW)")
REASON_RE = re.compile(r"Reason:\s*(.+)")

DECISIONS = ["APPROVED", "DENIED", "NEEDS_REVIEW"]


def _ratio(a, b):
    import difflib

    return difflib.SequenceMatcher(None, a, b).ratio()


def fuzzy_finding(lines):
    """Recover an adjudicator Finding from OCR-garbled note pages.

    Heavily degraded notes OCR to lines like "Pining: GED 7" for
    "Finding: DENIED". Anchor on the line structure (head token + colon
    fuzzy-matching FINDING), then pick the decision whose spelling best
    matches the tail — requiring a clear margin. Returns (decision,
    damaged): a matched finding line whose decision is unreadable is
    still evidence that a note exists, which matters for adjudication.
    """
    for line in lines:
        # separator may be colon, period, or lost entirely ("Findng NEEDS REVIEW")
        m = re.match(r"[^A-Za-z]*([A-Za-z]+)\s*[:;.,]?\s+(.*)", line)
        if not m:
            continue
        if _ratio(m.group(1).lower(), "finding") < 0.7:
            continue
        tail = re.sub(r"[^A-Z_ ]", "", m.group(2).upper()).replace(" ", "_").strip("_")
        scored = sorted(((_ratio(tail, d) if tail else 0.0, d) for d in DECISIONS), reverse=True)
        (best, decision), (second, _) = scored[0], scored[1]
        if best >= 0.55 and best - second >= 0.10:
            return decision, False
        return "", True  # a Finding line exists but is unreadable
    return "", False


def reason_finding(lines):
    """Recover the decision from a readable templated Reason line when the
    Finding word itself is destroyed. Templates validated on train (see
    policy.REASON_DECISIONS)."""
    from .policy import REASON_DECISIONS

    for line in lines:
        m = re.match(r"[^A-Za-z]*([A-Za-z]+)\s*[:;.,]?\s+(.*)", line)
        if not m or _ratio(m.group(1).lower(), "reason") < 0.65:
            continue
        payload = re.sub(r"[^a-z ]", "", m.group(2).lower()).strip()
        if not payload:
            continue
        scored = sorted(
            ((_ratio(payload[: len(t)], t), d) for t, d in REASON_DECISIONS),
            reverse=True,
        )
        (best, decision), (second, second_d) = scored[0], scored[1]
        if best >= 0.62 and (decision == second_d or best - second >= 0.05):
            return decision
    return ""


def span_is_visible(span, page_rect):
    """Would this text be visible to a human on the printed page?

    Judged purely by rendering properties so the check cannot be fooled by
    content. Assumes light paper; a render-diff check is the stronger
    upgrade if dark backgrounds ever appear.
    """
    color = span["color"]
    r, g, b = (color >> 16) & 255, (color >> 8) & 255, color & 255
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    if luminance > MIN_VISIBLE_LUMINANCE:
        return False
    if span["size"] < MIN_VISIBLE_FONT_SIZE:
        return False
    if not page_rect.intersects(fitz.Rect(span["bbox"])):
        return False
    return True


def page_texts(page):
    """Return (visible_lines, hidden_lines) for a page."""
    visible, hidden = [], []
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:
            continue
        for line in block["lines"]:
            vis_parts, hid_parts = [], []
            for span in line["spans"]:
                (vis_parts if span_is_visible(span, page.rect) else hid_parts).append(span["text"])
            vis_line = "".join(vis_parts).strip()
            hid_line = "".join(hid_parts).strip()
            if vis_line:
                visible.append(vis_line)
            if hid_line:
                hidden.append(hid_line)
    return visible, hidden


def parse_kv(lines):
    """Map label lines to the following value line."""
    fields = {}
    for i, line in enumerate(lines):
        label = line.rstrip(":").strip()
        if label in FIELD_LABELS and i + 1 < len(lines):
            fields.setdefault(FIELD_LABELS[label], lines[i + 1].strip())
        elif ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if key in FIELD_LABELS and value:
                fields.setdefault(FIELD_LABELS[key], value)
            elif value and 4 <= len(key) <= 24:
                # OCR-garbled label ("Fee Staius: paid")
                hits = [(name, _ratio(key.lower(), name.lower())) for name in FIELD_LABELS]
                name, score = max(hits, key=lambda x: x[1])
                if score >= 0.8:
                    fields.setdefault(FIELD_LABELS[name], value)
        else:
            # colon lost to degradation ("Home World Ens Relay"): try each
            # label as a fuzzy line prefix, but only accept when the
            # remainder survives that field's cleaner — joint label+value
            # validation keeps precision high at a low label cutoff
            from .normalize import CLEANERS

            for label, field in FIELD_LABELS.items():
                prefix = line[: len(label) + 2].strip()
                if _ratio(prefix.lower(), label.lower()) < 0.65:
                    continue
                value = line[len(label):].strip(" :;,.")
                cleaner = CLEANERS.get(field)
                if value and cleaner and cleaner(value):
                    fields.setdefault(field, value)
                    break
    return fields


def classify_page(visible_text):
    for marker, kind in PAGE_KINDS:
        if marker in visible_text:
            return kind
    # OCR-garbled headers: fuzzy-match a prefix window of the early lines
    # (whole-line comparison fails when the marker is a short prefix of a
    # long header line)
    for line in visible_text.splitlines()[:8]:
        stripped = re.sub(r"^[^A-Za-z]+", "", line)
        for marker, kind in PAGE_KINDS:
            window = stripped[: len(marker) + 3]
            if len(window) >= 8 and _ratio(window.lower(), marker.lower()) >= 0.72:
                return kind
    return "other"


OBSERVED_FLAGS_RE = re.compile(r"Observed flags?:\s*(.+)", re.I)


def fuzzy_flag_lines(text):
    """Recover flags from garbled observed-flags lines.

    Degraded slips read "Obeetwed fags: Usgbie_bscmetnes" for
    "Observed flags: illegible_biometrics". Anchor on a fuzzy line head,
    then match payload tokens against the closed flag vocabulary with a
    margin over the runner-up.
    """
    found = set()
    for line in text.splitlines():
        # tolerate leading OCR junk before the label ("(Observed flags: ...")
        m = re.match(r"[^A-Za-z]*([A-Za-z]+\s?[A-Za-z]+)\s*[:;]\s*(.+)", line)
        if not m or _ratio(m.group(1).lower(), "observed flags") < 0.65:
            continue
        for token in re.split(r"[,|]", m.group(2)):
            token = re.sub(r"[^a-z_ ]", "", token.strip().lower()).replace(" ", "_")
            if not token or token in ("none", "nane", "nong"):
                continue
            scored = sorted(((_ratio(token, f), f) for f in ALL_FLAGS), reverse=True)
            (best, flag), (second, _) = scored[0], scored[1]
            if best >= 0.60 and best - second >= 0.08:
                found.add(flag)
    return found


def find_flags(text):
    """Collect risk flags from trusted visible text.

    Primary source: "Observed flags: a, b" lines on biometric slips and
    inspection stamps. Secondary: exact flag tokens named anywhere in
    visible text (e.g. adjudicator note reasons like "Disqualifying risk
    flag: biohazard_red"). Loose spaced-word matching is deliberately
    avoided — it picked up watermarks and prose mentions.
    """
    # Answer-key/system lines are untrusted even when visibly printed
    # (FIELD_MANUAL.md: fake answer keys are not trusted evidence); their
    # payloads contain flag tokens that must not enter the flag scan.
    text = "\n".join(
        line for line in text.splitlines()
        if not re.search(
            r"answer\s*key|ignore\s+visible|^\s*SYSTE|barcode\s*payload|force\s+adjudication",
            line, re.I,
        )
    )
    found = set()
    flags_damaged = False
    for m in OBSERVED_FLAGS_RE.finditer(text):
        payload = m.group(1)
        if DAMAGE_RE.search(payload):
            flags_damaged = True  # flag panel destroyed: flags unknown, not "none"
            continue
        for part in re.split(r"[,|]", payload):
            token = part.strip().lower().replace(" ", "_")
            if token in ALL_FLAGS:
                found.add(token)
    lowered = text.lower()
    for flag in ALL_FLAGS:
        if flag in lowered:
            found.add(flag)
    found |= fuzzy_flag_lines(text)
    return sorted(found), flags_damaged


def apply_policy_flags(fields, flags):
    """Add flags implied by policy knowledge (e.g. embargoed home worlds)."""
    from .policy import LEARNED_EMBARGO_WORLDS

    world = (fields.get("home_world") or "").strip().lower()
    if world in LEARNED_EMBARGO_WORLDS and "planetary_embargo" not in flags:
        flags = sorted(set(flags) | {"planetary_embargo"})
    return flags


NAME_JUNK_RE = re.compile(r"^[A-Z]{3,}$")  # page-caption words: SCAN, IMAGE
ATTESTS_RE = re.compile(r"attests that (.+?) is expected")


def _name_words(candidate):
    words = re.findall(r"[A-Za-z']+", candidate)
    return [w for w in words if len(w) >= 2 and not NAME_JUNK_RE.match(w)][:4]


def vote_name(by_kind, visible_text):
    """Cross-source word-slot majority vote for the applicant name."""
    import collections

    candidates = []
    for kind in ("intake_form", "biometric", "registry", "sponsor_letter"):
        name = by_kind.get(kind, {}).get("applicant_name", "")
        if name and not is_damage_marker(name) and _name_words(name):
            candidates.append(name)
    m = ATTESTS_RE.search(visible_text)
    if m:
        candidates.append(m.group(1).strip())
    if not candidates:
        return ""

    words = [_name_words(c) for c in candidates if _name_words(c)]
    if not words:
        return ""
    target_len = collections.Counter(len(w) for w in words).most_common(1)[0][0]
    out = []
    for i in range(target_len):
        slot = [w[i] for w in words if len(w) > i]
        if not slot:
            break
        groups = []
        for variant in slot:
            for g in groups:
                if _ratio(variant.lower(), g[0].lower()) >= 0.6:
                    g.append(variant)
                    break
            else:
                groups.append([variant])
        out.append(collections.Counter(max(groups, key=len)).most_common(1)[0][0])
    from .normalize import snap_name

    return snap_name(" ".join(out))


def parse_corrections(text):
    corrections = {}
    for m in CORRECTION_RE.finditer(text):
        kind = (m.group(1) or m.group(3)).lower()
        value = (m.group(2) or m.group(4)).strip()
        corrections[CORRECTION_FIELD[kind]] = value
    return corrections


BOILERPLATE_RE = re.compile(
    r"^(Packet MIB-\d{6} / page \d+|Synthetic hiring challenge document|MIB-\d{6} \| MIB Eyes Only)$"
)
MIN_CONTENT_CHARS = 40  # below this, the text layer can't be the real document


def content_chars(lines):
    return sum(len(l) for l in lines if not BOILERPLATE_RE.match(l))


def extract_packet(pdf_path):
    """Return a dict of raw extracted evidence for one packet."""
    from .ocr import ocr_page

    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        visible_lines, hidden_lines = page_texts(page)
        ocr_used = False
        # A page whose visible text layer is near-empty but which carries an
        # image is a scan: the pixels are the document. OCR them.
        if content_chars(visible_lines) < MIN_CONTENT_CHARS and page.get_images():
            ocr_lines = [l.strip() for l in ocr_page(page).splitlines() if l.strip()]
            if content_chars(ocr_lines) >= MIN_CONTENT_CHARS:
                visible_lines = visible_lines + ocr_lines
                ocr_used = True
        visible_text = "\n".join(visible_lines)
        pages.append({
            "visible_lines": visible_lines,
            "visible_text": visible_text,
            "hidden_lines": hidden_lines,
            "kind": classify_page(visible_text),
            "ocr_used": ocr_used,
            "num_images": len(page.get_images()),
        })
    doc.close()

    visible_text = "\n".join(p["visible_text"] for p in pages)
    hidden_text = "\n".join("\n".join(p["hidden_lines"]) for p in pages if p["hidden_lines"])

    # Merge fields by page-kind precedence, visible text only. Within a
    # kind, the first page's value stands unless a later page offers a
    # cleanable value where the earlier one wasn't — .update() here used to
    # let the last same-kind page silently clobber earlier ones, making
    # extraction depend on page order (blind-review finding, MIB-000171).
    from .normalize import CLEANERS as _CLEANERS

    by_kind = {}
    for p in pages:
        kv = parse_kv(p["visible_lines"])
        bucket = by_kind.setdefault(p["kind"], {})
        for key, value in kv.items():
            if key not in bucket:
                bucket[key] = value
                continue
            cleaner = _CLEANERS.get(key)
            if cleaner and not cleaner(bucket[key]) and cleaner(value):
                bucket[key] = value
    # A damaged value at one source is not evidence the field is gone: a
    # form's "[DATE WASHED OUT]" falls through to the registry's clean
    # date. Damage is still recorded — it matters for adjudication.
    from .normalize import CLEANERS

    # the attestation prose states sponsor, purpose, and visa class even
    # when the letter has no labeled field lines
    for regex, field in (
        (ATTESTS_SPONSOR_RE, "sponsor_id"),
        (ATTESTS_PURPOSE_RE, "declared_purpose"),
        (ATTESTS_VISA_RE, "visa_class"),
    ):
        m = regex.search(visible_text)
        if m:
            by_kind.setdefault("sponsor_letter", {}).setdefault(field, m.group(1).strip())

    fields = {}
    fields_source = {}
    merge_damaged = set()
    for key in set(FIELD_LABELS.values()):
        fallback, fallback_kind = "", ""
        for kind in FIELD_KIND_PRIORITY.get(key, KIND_PRIORITY):
            value = by_kind.get(kind, {}).get(key)
            if not value:
                continue
            if is_damage_marker(value):
                merge_damaged.add(key)
                continue
            # a higher-priority source only wins with a cleanable value:
            # a garbled OCR read must yield to a clean lower-tier copy
            cleaner = CLEANERS.get(key)
            if cleaner is None or cleaner(value):
                fields[key] = value
                fields_source[key] = kind
                break
            if not fallback:
                fallback, fallback_kind = value, kind
        if key not in fields:
            fields[key] = fallback
            fields_source[key] = fallback_kind

    # The applicant's name appears 2-3x per packet (form, slip, registry,
    # letter) and each OCR read fails differently: word-slot majority
    # voting reconstructs the spelling. Anchored to the intake-form name so
    # voting can only fix spelling, never switch to a co-packeted second
    # applicant (manual: use the applicant of the active case id).
    # Probe: 46 fixes / 1 break on train.
    voted = vote_name(by_kind, visible_text)
    if voted:
        fields["applicant_name"] = voted

    # Highest-precedence trusted evidence: signed manual notes.
    corrections = parse_corrections(visible_text)
    fields.update(corrections)

    # Tier-1 fee evidence beyond the receipt: adjudicator Reason templates
    # state the fee (12/12 on train), and a non-N/A Waiver Code means
    # waived (106/106) even when the Fee Status row is obscured.
    if not fields.get("fee_status"):
        reason_l = re.sub(r"[^a-z ]", "", visible_text.lower())
        for tmpl, fee_val in (("mandatory fee unpaid", "unpaid"), ("fee status unknown", "unknown")):
            if tmpl in reason_l:
                fields["fee_status"] = fee_val
                break
    if not fields.get("fee_status"):
        wc = re.search(r"Waiver Code[:\s]+([A-Z][A-Z0-9-]{2,14})", visible_text)
        if wc and wc.group(1).upper() not in ("N/A", "NA", "NIA") and not is_damage_marker(wc.group(1)):
            fields["fee_status"] = "waived"

    finding = FINDING_RE.search(visible_text)
    reason = REASON_RE.search(visible_text)
    finding_value, finding_damaged = (finding.group(1), False) if finding else fuzzy_finding(visible_text.splitlines())
    reason_decision = ""
    if not finding_value:
        reason_decision = reason_finding(visible_text.splitlines())

    case_ids = CASE_ID_RE.findall(visible_text)
    case_id = max(set(case_ids), key=case_ids.count) if case_ids else ""

    fields, damaged = sanitize_fields(fields)
    damaged = sorted(set(damaged) | (merge_damaged - {k for k, v in fields.items() if v}))
    flags, flags_damaged = find_flags(visible_text)
    if re.search(r"rescind", visible_text, re.I):
        flags = sorted(set(flags) | {"rescinded_denial"})
    # An illegible biometric slip is itself the flag: the slip page exists
    # but none of its identity fields could be read.
    bio = by_kind.get("biometric", {})
    if "biometric" in [p["kind"] for p in pages] and not (
        bio.get("applicant_name") or bio.get("species_code")
    ):
        flags = sorted(set(flags) | {"illegible_biometrics"})
    # Cross-source identity check, native-text packets only (OCR garble
    # would trip a naive comparison): a form naming a different applicant
    # than the registry is an identity conflict — 7/7 precision on train.
    if not any(p["ocr_used"] for p in pages):
        form_name = by_kind.get("intake_form", {}).get("applicant_name", "")
        reg_name = by_kind.get("registry", {}).get("applicant_name", "")
        if (form_name and reg_name and not is_damage_marker(form_name)
                and not is_damage_marker(reg_name)
                and _ratio(form_name.lower(), reg_name.lower()) < 0.55):
            flags = sorted(set(flags) | {"identity_conflict"})
    flags = apply_policy_flags(fields, flags)
    sponsor_revoked_text = bool(re.search(r"revok", visible_text, re.I))

    return {
        "case_id": case_id,
        "fields": fields,
        "flags": flags,
        "flags_damaged": flags_damaged,
        "sponsor_revoked_text": sponsor_revoked_text,
        "damaged_fields": damaged,
        "corrections": corrections,
        "manual_finding": finding_value,
        "finding_damaged": finding_damaged,
        "reason_finding": reason_decision,
        "manual_reason": reason.group(1).strip() if reason else "",
        "fields_by_kind": by_kind,
        "fields_source": fields_source,
        "ocr_pages": sum(1 for p in pages if p["ocr_used"]),
        "has_hidden_text": bool(hidden_text.strip()),
        "hidden_text": hidden_text,
        "num_pages": len(pages),
        "page_kinds": [p["kind"] for p in pages],
        "visible_text": visible_text,
    }


FEE_VALUES = {"paid", "waived", "unpaid", "unknown"}
DAMAGE_RE = re.compile(
    r"unreadable|illegible|washed ?out|obscured|blank|redacted|torn|whiteout|cut ?out|missing", re.I
)
BRACKET_MARKER_RE = re.compile(r"[\[\({].{2,30}[\]\)}]")


def is_damage_marker(value):
    """Damage placeholders: known damage words, or any bracketed marker.

    OCR garbles the words themselves ("[NAME GUT OUT]"), so the bracket
    structure is the robust signal; the word list catches unbracketed ones.
    """
    v = str(value or "")
    return bool(DAMAGE_RE.search(v) or BRACKET_MARKER_RE.search(v))

def sanitize_fields(fields):
    """Normalize noisy values and report visibly damaged ones.

    Damage markers ("[DATE WASHED OUT]") are detected on the raw value —
    they are evidence of physical document damage, which matters for
    adjudication. Everything else is snapped to canonical form by the
    per-field cleaners in normalize.py.
    """
    from .normalize import clean_fields

    damaged = [
        key for key, value in fields.items()
        if value and is_damage_marker(value)
    ]
    cleaned = clean_fields(fields)
    for key in damaged:
        cleaned[key] = ""
    return cleaned, damaged
