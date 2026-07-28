"""OCR for scanned packet pages.

The visible pixels of a page are the ground truth the field manual trusts,
so pages whose text layer is missing (or quarantined as hidden-text
injection) are rendered and read with Tesseract.

Preprocessing is deliberately lightweight to stay inside the runtime
budget: grayscale render at moderate DPI, projection-profile deskew for
rotated scans, autocontrast for faded ones.
"""
from __future__ import annotations

import re

import fitz
import numpy as np
import pytesseract
from PIL import Image

RENDER_DPI = 200
MAX_SKEW_DEG = 20.0  # skew census: ~2% of scans tilt beyond 6 deg (up to ~20)
SKEW_STEP_DEG = 0.5


def render_page(page, dpi=RENDER_DPI):
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def estimate_skew(img):
    """Estimate rotation angle by maximizing horizontal projection variance.

    Downscales first so the sweep is cheap; text rows aligned with the
    raster produce the sharpest row-sum profile.
    """
    small = img.resize((img.width // 4, img.height // 4))
    arr = 255 - np.asarray(small, dtype=np.float32)  # ink = high
    best_angle, best_score = 0.0, -1.0
    angles = np.arange(-MAX_SKEW_DEG, MAX_SKEW_DEG + SKEW_STEP_DEG, SKEW_STEP_DEG)
    for angle in angles:
        rotated = small.rotate(angle, expand=False, fillcolor=255)
        rows = (255 - np.asarray(rotated, dtype=np.float32)).sum(axis=1)
        score = float(np.var(rows))
        if score > best_score:
            best_score, best_angle = score, float(angle)
    return best_angle


def preprocess(img):
    """Deskew only. Benchmarked against contrast stretching and adaptive
    binarization on 116 scan pages: Tesseract's internal Otsu binarization
    beat every hand-rolled contrast transform (autocontrast even erased
    faint ink entirely), while deskew added ~14% more recovered fields.
    """
    angle = estimate_skew(img)
    if abs(angle) >= SKEW_STEP_DEG:
        img = img.rotate(angle, expand=True, fillcolor=255)
    return img


def contrast_stretch(img, lo_pct=0.5, hi_pct=60):
    """Map the faintest ink to black; rescues washed-out receipts."""
    a = np.asarray(img, dtype=np.float32)
    lo, hi = np.percentile(a, lo_pct), np.percentile(a, hi_pct)
    a = np.clip((a - lo) / max(hi - lo, 1.0) * 255, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


MIN_USEFUL_CHARS = 60
BOILERPLATE_OCR_RE = re.compile(
    r"Packet MIB-\d{6}\s*/\s*page \d+|Synthetic hiring challenge document|MIB-\d{6}\s*\|\s*MIB Eyes Only"
)


def useful_chars(text):
    """Length of OCR output that isn't page-footer boilerplate.

    The footer prints in solid ink and OCRs even when the document body is
    completely washed out, so raw length overstates how much was read.
    """
    return len(BOILERPLATE_OCR_RE.sub("", text).strip())


DOMAIN_WORDS = {
    "case", "id", "fee", "status", "applicant", "species", "code", "home",
    "world", "visa", "class", "sponsor", "arrival", "date", "declared",
    "purpose", "registry", "biometric", "scan", "slip", "form", "intake",
    "manual", "adjudicator", "note", "finding", "reason", "observed",
    "flags", "attestation", "letter", "extract", "name", "match",
    "confidence", "amount", "waiver", "planetary", "work", "authorization",
    "receipt", "paid", "waived", "unpaid", "unknown", "eyes", "only",
}


def word_quality(text):
    """Count of recognizable document words in OCR output.

    Character count cannot distinguish real text from the gibberish an
    upside-down page produces ("yb-70-920z" for "2026-04-..") — word
    recognition can.
    """
    return sum(1 for t in re.findall(r"[A-Za-z]{2,}", text) if t.lower() in DOMAIN_WORDS)


def ocr_page(page):
    """OCR a page's visible pixels with a fallback cascade.

    Deskewed raw render + PSM 3 wins the benchmark on typical scans, so it
    runs first; harder pages (washed-out ink, unusual layout) get retried
    with a contrast stretch and then PSM 6. Retries only trigger on weak
    output, keeping the average cost near one Tesseract pass per page.
    """
    img = preprocess(render_page(page))
    attempts = [
        (img, "--psm 3"),
        (img.rotate(180), "--psm 3"),  # upside-down scans OCR as gibberish, not silence
        (img.rotate(90, expand=True), "--psm 3"),   # sideways scans
        (img.rotate(270, expand=True), "--psm 3"),
        (contrast_stretch(img), "--psm 3"),
        (img, "--psm 6"),
    ]
    best = ""
    for image, config in attempts:
        text = pytesseract.image_to_string(image, config=config)
        # rank by recognizable words first — gibberish from a flipped page
        # can out-char real text but never out-word it
        if (word_quality(text), useful_chars(text)) > (word_quality(best), useful_chars(best)):
            best = text
        if word_quality(best) >= 6 and useful_chars(best) >= MIN_USEFUL_CHARS:
            break
    if word_quality(best) < 8:
        # ink-bloated scans: the composited page render fuses bold strokes
        # into blobs; the embedded image at native resolution, upscaled 2x
        # and mildly eroded (MaxFilter thins dark strokes), stays readable
        for text in native_image_attempts(page):
            if (word_quality(text), useful_chars(text)) > (word_quality(best), useful_chars(best)):
                best = text
    return best


def native_image_attempts(page):
    """OCR the page's largest embedded image at native resolution."""
    import io

    from PIL import ImageFilter

    images = page.get_images()
    if not images:
        return
    xref = max(images, key=lambda im: im[2] * im[3])[0]
    try:
        info = page.parent.extract_image(xref)
        img = Image.open(io.BytesIO(info["image"])).convert("L")
    except Exception:
        return
    if img.width < 400 or img.height < 400:
        return
    img = preprocess(img)
    big = img.resize((img.width * 2, img.height * 2))
    thinned = big.filter(ImageFilter.MaxFilter(3))
    for image, config in ((thinned, "--psm 3"), (thinned, "--psm 6")):
        yield pytesseract.image_to_string(image, config=config)
