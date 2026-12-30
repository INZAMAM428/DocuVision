from io import BytesIO
from unittest import TestCase, skipUnless
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from fastapi.testclient import TestClient

from app import app
from benchmark import raster
from engine import extract, parse, tesseract
from samples import receipt, sample


class DocumentTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_types(self):
        for name in ["Invoice", "Receipt", "Purchase order"]:
            with self.subTest(kind=name):
                data = extract(sample(name), "test.pdf")
                self.assertEqual(data["kind"], name)
                self.assertEqual(len(data["items"]), 3)
                self.assertEqual(data["fields"]["total"]["value"], "388.80")

    def test_issue_and_due(self):
        f = extract(sample(), "bill.pdf")["fields"]
        self.assertEqual(f["date"]["value"], "2026-11-18")
        self.assertEqual(f["due"]["value"], "2026-12-18")
        self.assertNotEqual(f["date"]["line"], f["due"]["line"])

    def test_no_invented_amount(self):
        fields, lines = parse(
            [{"lines": [{"text": "Due date: 2026-09-30"}, {"text": "Subtotal 42.00"}]}]
        )
        self.assertEqual(fields["total"]["value"], "")
        self.assertEqual(fields["date"]["value"], "")
        self.assertEqual(lines, [])

    def test_multi_page(self):
        r = self.client.post(
            "/api/extract", files={"file": ("note.pdf", sample(pages=2))}
        )
        self.assertEqual(r.status_code, 200)
        pages = r.json()["pages"]
        self.assertEqual(len(pages), 2)
        self.assertIn("Delivery notes", [l["text"] for l in pages[1]["lines"]])

    def test_pdf_limit(self):
        with self.assertRaisesRegex(ValueError, "12 pages"):
            extract(sample(pages=13), "large.pdf")

    def test_invalid(self):
        for content in (b"", b"invalid", b"%PDF-incomplete"):
            self.assertEqual(
                self.client.post(
                    "/api/extract", files={"file": ("bad.pdf", content)}
                ).status_code,
                400,
            )

    def test_origin(self):
        self.assertEqual(
            self.client.post(
                "/api/workbook", json={}, headers={"Origin": "https://outside.invalid"}
            ).status_code,
            403,
        )

    def test_ocr_optional(self):
        with patch("engine.tesseract", return_value=None):
            self.assertEqual(extract(receipt(), "test.pdf")["kind"], "Receipt")
            with self.assertRaisesRegex(ValueError, "Tesseract"):
                extract(raster(receipt()), "test.png")

    def test_receipt(self):
        d = extract(receipt(), "slip.pdf")
        self.assertEqual(d["fields"]["total"]["value"], "550.00")
        self.assertEqual(d["fields"]["currency"]["value"], "PKR")
        self.assertEqual(d["fields"]["tax"]["value"], "50.00")
        self.assertEqual(len(d["items"]), 2)

    @skipUnless(tesseract(), "Tesseract required")
    def test_raster(self):
        d = extract(raster(receipt()), "scan.png")
        self.assertEqual(d["pages"][0]["method"], "OCR")
        self.assertEqual(d["fields"]["currency"]["value"], "PKR")
        self.assertEqual(d["fields"]["total"]["value"], "550.00")

    @skipUnless(tesseract(), "Tesseract required")
    def test_force(self):
        d = extract(sample(), "sample.pdf", True)
        self.assertEqual(d["pages"][0]["method"], "OCR")
        self.assertEqual(d["fields"]["number"]["value"], "INV-1048")

    def test_export(self):
        data = dict(
            filename="test.pdf",
            kind="Invoice",
            fields={"vendor": "=2+2", "number": "000123"},
            items=[dict(description="A & B", quantity="2", price="25", amount="50")],
        )
        result = self.client.post("/api/workbook", json=data)
        self.assertEqual(result.status_code, 200)
        with ZipFile(BytesIO(result.content)) as z:
            self.assertIsNone(z.testzip())
            for name in z.namelist():
                ElementTree.fromstring(z.read(name))
            summary = z.read("xl/worksheets/sheet1.xml")
            self.assertNotIn(b"<f>", summary)
            self.assertIn(b"000123", summary)
            self.assertIn(b"=2+2", summary)
            self.assertIn(b"<v>50</v>", z.read("xl/worksheets/sheet2.xml"))
