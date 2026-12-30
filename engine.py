"""Native PDF words, optional OCR, layout matching and text classification."""

import base64
import csv
import io
import os
import re
import shutil
import subprocess
from pathlib import Path
from threading import Lock

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageOps
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

PDF_LOCK = Lock()
TYPES = ["Invoice", "Receipt", "Purchase order", "Other"]
TRAIN = {
    "Invoice": [
        "tax invoice number date subtotal due date",
        "invoice payment terms balance due",
        "commercial invoice total due bill to",
        "invoice no invoice date total",
        "invoice amount due net 30",
        "invoice vendor customer",
    ],
    "Receipt": [
        "cash receipt paid thank you",
        "payment receipt receipt number",
        "receipt no total paid",
        "sale receipt tender cash change",
        "receipt order total",
        "receipt date amount",
    ],
    "Purchase order": [
        "purchase order po number supplier",
        "purchase order ship to",
        "po no purchase order total",
        "purchase order date buyer",
        "purchase order no quantity",
        "purchase order please supply",
    ],
    "Other": [
        "business letter sincerely",
        "meeting minutes agenda discussion",
        "delivery note packing slip",
        "technical report summary",
        "statement account balance",
        "employment agreement signature",
    ],
}
MODEL = make_pipeline(
    TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=8, random_state=42)
)
MODEL.fit(
    [t for group in TRAIN.values() for t in group],
    [k for k, g in TRAIN.items() for _ in g],
)


def classify(text):
    probs = MODEL.predict_proba([text[:4000].lower()])[0]
    prob = float(probs.max())
    return (
        str(MODEL.classes_[probs.argmax()]) if prob >= 0.46 else "Other",
        round(prob, 3),
    )


def tesseract():
    program = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if not program:
        for folder in ("ProgramFiles", "LOCALAPPDATA"):
            if folder in os.environ:
                path = Path(os.environ[folder]) / "Tesseract-OCR" / "tesseract.exe"
                if path.is_file():
                    return str(path)
    return program


def ocr(im):
    exe = tesseract()
    if not exe:
        raise ValueError(
            "Scans need Tesseract OCR with English data. Install it and restart DocuVision."
        )
    buf = io.BytesIO()
    ImageOps.autocontrast(im.convert("L")).save(buf, "PNG")
    try:
        p = subprocess.run(
            [exe, "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
            input=buf.getvalue(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=40,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(
            "OCR failed. Check Tesseract and the English language pack or try a smaller page."
        ) from exc
    words = []
    for row in csv.DictReader(
        io.StringIO(p.stdout.decode("utf-8", errors="replace")),
        delimiter="\t",
        quoting=csv.QUOTE_NONE,
    ):
        if not (row.get("text") or "").strip():
            continue
        x, y, w, h = [int(row[k]) for k in ("left", "top", "width", "height")]
        words.append(
            (
                row["text"],
                x / im.width,
                y / im.height,
                (x + w) / im.width,
                (y + h) / im.height,
                float(row["conf"]),
            )
        )
    return words


def combine(words):
    groups = []
    for word in sorted(words, key=lambda w: (w[2] + w[4]) / 2):
        center = (word[2] + word[4]) / 2
        if not groups or abs(center - groups[-1][0]) > max(
            0.004, (word[4] - word[2]) * 0.65
        ):
            groups.append((center, []))
        groups[-1][1].append(word)
    lines = []
    for _, row in groups:
        row.sort(key=lambda w: w[1])
        left = min(w[1] for w in row)
        top = min(w[2] for w in row)
        box = [left, top, max(w[3] for w in row) - left, max(w[4] for w in row) - top]
        conf = [w[5] for w in row if w[5] is not None and w[5] >= 0]
        lines.append(
            dict(
                text=" ".join(w[0] for w in row),
                box=box,
                confidence=round(sum(conf) / len(conf), 1) if conf else None,
            )
        )
    return lines


def page_data(im, words):
    native = words is not None
    if not native:
        words = ocr(im)
    lines = combine(words)
    im.thumbnail((1050, 1400))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=89)
    return dict(
        method="PDF text" if native else "OCR",
        lines=lines,
        preview="data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
    )


def pages(data, force=False):
    if b"%PDF-" in data[:1024]:
        with PDF_LOCK:
            doc = pdfium.PdfDocument(data)
            try:
                if not 1 <= len(doc) <= 12:
                    raise ValueError("Use a PDF with 1–12 pages.")
                with pdfplumber.open(io.BytesIO(data)) as pdf:
                    for i, p in enumerate(pdf.pages):
                        pg = doc[i]
                        try:
                            scale = min(2.8, 2100 / max(pg.get_size()))
                            im = pg.render(scale=scale).to_pil().copy()
                        finally:
                            pg.close()
                        raw = [] if force else p.extract_words()
                        words = [
                            (
                                w["text"],
                                w["x0"] / p.width,
                                w["top"] / p.height,
                                w["x1"] / p.width,
                                w["bottom"] / p.height,
                                None,
                            )
                            for w in raw
                        ]
                        yield page_data(
                            im, words if sum(len(w[0]) for w in words) >= 18 else None
                        )
                        p.close()
            finally:
                doc.close()
    else:
        with Image.open(
            io.BytesIO(data), formats=["PNG", "JPEG", "WEBP", "BMP"]
        ) as img:
            if img.width * img.height > 20000000 or min(img.size) < 32:
                raise ValueError(
                    "Choose an image between 32 px per side and 20 megapixels."
                )
            im = ImageOps.exif_transpose(img).convert("RGB")
            im.thumbnail((2400, 2400))
            yield page_data(im, None)


DATE = r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|[A-Za-z]{3,9} \d{1,2},? \d{4})"
CODE = r"(USD|EUR|GBP|PKR|INR|AED|CAD|AUD|SAR|JPY)"
PRICE = r"([0-9][0-9,]*(?:\.\d{1,2})?)"
AMOUNT = (
    r"\s*[:=]?\s*(?:(?:USD|EUR|GBP|PKR|INR|AED|CAD|AUD|SAR|JPY|[$£€])\s*)?"
    + PRICE
    + r"(?![\d.])"
)
RULES = {
    "number": r"\b(?:invoice|receipt|purchase order|p\.?o\.?)\s*(?:number|no\.?|id|#|ref)\s*[:#-]?\s*([A-Z0-9][\w./-]*\d[\w./-]*|\d)\b",
    "vendor": r"^(?:supplier|vendor|sold by|from)\s*:\s*(.+?)(?=\s+(?:invoice|receipt|purchase order|date|po)\b|$)",
    "customer": r"^(?:bill(?:ed)? to|customer|buyer|ship to)\s*:\s*(.+?)(?=\s+(?:currency|date|due date|invoice)\b|$)",
    "date": r"(?<!due )\b(?:(?:invoice|receipt|issue|order|purchase)\s+)?date\s*[:.-]?\s*"
    + DATE,
    "due": r"\bdue date\s*[:.-]?\s*" + DATE,
    "currency": r"\b" + CODE + r"\b",
    "subtotal": r"^sub\s*total" + AMOUNT,
    "tax": r"^(?:sales tax|tax|vat|gst)(?:\s*\(?[0-9.]+%\)?)?" + AMOUNT,
    "total": r"^(?:grand total|total(?: amount| due| paid)?|amount due|balance due|net total)"
    + AMOUNT,
}
ITEM = re.compile(
    r"^(.+?)\s+(\d+(?:\.\d+)?)\s+[$£€]?" + PRICE + r"\s+[$£€]?" + PRICE + r"$"
)


def parse(pages):
    fields = {k: dict(value="", page=None, line=None) for k in RULES}
    items = []
    for p, page in enumerate(pages):
        for i, line in enumerate(page["lines"]):
            s = line["text"].strip()
            for key, pattern in RULES.items():
                match = re.search(pattern, s, re.I)
                if match and (not fields[key]["value"] or key == "total"):
                    value = match[1].strip()
                    if key in ("subtotal", "tax", "total"):
                        value = value.replace(",", "")
                    fields[key] = dict(
                        value=value.upper() if key == "currency" else value,
                        page=p,
                        line=i,
                    )
            m = ITEM.match(s)
            if m and re.search("[A-Za-z]", m[1]):
                items.append(
                    dict(
                        description=m[1],
                        quantity=m[2],
                        price=m[3].replace(",", ""),
                        amount=m[4].replace(",", ""),
                        page=p,
                        line=i,
                    )
                )
    return fields, items


def extract(data, name, force=False):
    if not data or len(data) > 16 * 1024 * 1024:
        raise ValueError("Select a nonempty file up to 16 MB.")
    pp = list(pages(data, force))
    text = "\n".join(l["text"] for p in pp for l in p["lines"])
    kind, score = classify(text)
    fields, items = parse(pp)
    return dict(
        filename=name,
        kind=kind,
        model_score=score,
        fields=fields,
        items=items,
        pages=pp,
    )
