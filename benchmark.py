"""Score controlled PDF and raster inputs against known field values."""

import io
import json
from collections import Counter

import pypdfium2 as pdfium

from engine import extract
from samples import sample


def raster(data):
    with pdfium.PdfDocument(data) as doc:
        im = doc[0].render(scale=2.7).to_pil().copy()
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def run():
    rows = []
    for kind, prefix in [
        ("Invoice", "INV"),
        ("Receipt", "RC"),
        ("Purchase order", "PO"),
    ]:
        for scan in [False, True]:
            pdf = sample(kind)
            data = raster(pdf) if scan else pdf
            result = extract(data, "fixture")
            actual = {k: v["value"] for k, v in result["fields"].items() if v["value"]}
            expected = dict(
                number=prefix + "-1048",
                vendor="Northline Supply",
                customer="Willow Studio",
                date="2026-11-18",
                currency="USD",
                subtotal="360.00",
                tax="28.80",
                total="388.80",
            )
            if kind == "Invoice":
                expected["due"] = "2026-12-18"
            differences = [
                k
                for k in sorted(set(actual) | set(expected))
                if actual.get(k) != expected.get(k)
            ]
            gold = [
                ("Desk organizer", "3", "32.00", "96.00"),
                ("Grid notebook", "8", "12.00", "96.00"),
                ("Task lamp", "2", "84.00", "168.00"),
            ]
            found = [
                tuple(item[k] for k in ["description", "quantity", "price", "amount"])
                for item in result["items"]
            ]
            rows.append(
                dict(
                    kind=kind,
                    method="scan" if scan else "native PDF",
                    predicted=result["kind"],
                    expected=len(expected),
                    found=len(actual),
                    exact=sum(actual.get(k) == v for k, v in expected.items()),
                    differences=differences,
                    matched_rows=sum((Counter(gold) & Counter(found)).values()),
                    predicted_rows=len(found),
                )
            )
    total = lambda key: sum(row[key] for row in rows)
    return dict(
        scope="Six synthetic documents sharing one layout",
        exact=total("exact"),
        expected=total("expected"),
        found=total("found"),
        field_f1=round(2 * total("exact") / (total("expected") + total("found")), 4),
        classified=sum(r["kind"] == r["predicted"] for r in rows),
        matched_rows=total("matched_rows"),
        predicted_rows=total("predicted_rows"),
        expected_rows=18,
        cases=rows,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
