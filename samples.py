"""Original, deterministic sample documents for demo and evaluation."""

from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas


def sample(kind="Invoice", serial=1048, pages=1):
    data = BytesIO()
    c = Canvas(data, pagesize=(560, 680), invariant=True)
    ink = "#172D36"
    green = "#007965"
    muted = "#50666B"

    def write(x, y, text, size=12, bold=False, color=ink, right=False):
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(HexColor(color))
        (c.drawRightString if right else c.drawString)(x, y, text)

    def rect(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, y, w, h, fill=1, stroke=0)

    for i in range(pages):
        rect(0, 672, 560, 8, green)
        rect(36, 598, 36, 36, green)
        write(45, 608, "N", 21, True, "#FFFFFF")
        write(83, 610, "Northline", 20, True)
        write(524, 609, kind.upper(), 21, True, ink, True)
        rect(36, 576, 488, 1, "#C8DAD8")
        if i == 0:
            write(36, 545, "Vendor: Northline Supply", 13, True)
            write(36, 523, "Portland, OR 97204", 11, False, muted)
            write(36, 476, "Bill to: Willow Studio", 13, True)
            write(36, 454, "Seattle, WA 98101", 11, False, muted)
            prefix = {"Invoice": "INV", "Receipt": "RC", "Purchase order": "PO"}[kind]
            write(310, 545, kind + " No: " + prefix + "-" + str(serial), 12, True)
            write(310, 520, "Date: 2026-11-18")
            if kind == "Invoice":
                write(310, 495, "Due date: 2026-12-18")
            write(310, 470, "Currency: USD")
            rect(36, 390, 488, 34, ink)
            for x, name in [
                (46, "Description"),
                (310, "Qty"),
                (390, "Unit price"),
                (514, "Amount"),
            ]:
                write(x, 402, name, 11, True, "#FFFFFF", x != 46)
            items = [
                ("Desk organizer", 3, 32),
                ("Grid notebook", 8, 12),
                ("Task lamp", 2, 84),
            ]
            for j, (name, n, price) in enumerate(items):
                y = 365 - j * 36
                write(46, y, name)
                write(310, y, str(n), 12, False, ink, True)
                write(390, y, f"{price:.2f}", 12, False, ink, True)
                write(514, y, f"{n * price:.2f}", 12, False, ink, True)
                rect(36, y - 12, 488, 1, "#DEE7E5")
            for j, (name, value) in enumerate(
                [("Subtotal", "360.00"), ("Tax", "28.80"), ("Total", "388.80")]
            ):
                y = 246 - j * 29
                if j == 2:
                    rect(302, y - 10, 222, 33, "#DCF3EB")
                write(312, y, name, 13, j == 2)
                write(514, y, value, 13, j == 2, ink, True)
            write(36, 133, "Thank you for your order.", 12, True, green)
        else:
            write(36, 510, "Delivery notes", 20, True)
            write(36, 474, "Three cartons received in good condition.")
        rect(36, 65, 488, 1, "#C8DAD8")
        write(36, 42, "Sample document", 10, False, muted)
        write(524, 42, f"Page {i + 1} of {pages}", 10, False, muted, True)
        c.showPage()
    c.save()
    return data.getvalue()


def receipt():
    """Narrow till slip with a different date convention and local currency."""
    data = BytesIO()
    c = Canvas(data, pagesize=(310, 440), invariant=True)
    for i, text in enumerate(
        [
            "CASH RECEIPT",
            "Sold by: River Books",
            "Receipt # 2759",
            "Date: 17/10/2026",
            "",
            "Notebook 2 180.00 360.00",
            "Pencil 4 35.00 140.00",
            "",
            "Sub total PKR 500.00",
            "GST 10% 50.00",
            "Grand Total PKR 550.00",
            "",
            "Thank you",
        ]
    ):
        c.setFont(
            "Courier-Bold" if i in (0, 10) else "Courier", 14 if i in (0, 10) else 12
        )
        c.drawString(22, 400 - i * 28, text)
    c.showPage()
    c.save()
    return data.getvalue()
