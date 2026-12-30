"""Serialize reviewed values as a two-sheet Office Open XML package."""

import re
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import BaseModel, Field

from engine import RULES


class Item(BaseModel):
    description: str
    quantity: str
    price: str
    amount: str


class Review(BaseModel):
    filename: str
    kind: str
    fields: dict[str, str]
    items: list[Item] = Field(max_length=2000)
    reviewed: bool = False


NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def relationships(entries):
    return (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{target}"/>'
            for i, (kind, target) in enumerate(entries, 1)
        )
        + "</Relationships>"
    )


def sheet(rows, widths):
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(widths, 1)
    )
    body = []
    for i, row in enumerate(rows, 1):
        cells = []
        for j, value in enumerate(row):
            value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))[:32767]
            ref = f"{chr(65 + j)}{i}"
            if (
                i > 1
                and j > 0
                and re.fullmatch(r"-?\d{1,12}(?:\.\d{1,4})?", value)
                and (len(row) == 4 or row[0] in {"Subtotal", "Tax", "Total"})
            ):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(
                    f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
                )
        body.append(f'<row r="{i}">' + "".join(cells) + "</row>")
    return f'<worksheet xmlns="{NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(body)}</sheetData></worksheet>'


def workbook(review):
    data = BytesIO()
    rows = [
        ["Field", "Reviewed value"],
        ["File", review.filename],
        ["Type", review.kind],
        ["Status", "Reviewed" if review.reviewed else "Draft"],
    ]
    rows.extend([[k.title(), review.fields.get(k, "")] for k in RULES])
    items = [["Description", "Quantity", "Unit price", "Amount"]] + [
        [i.description, i.quantity, i.price, i.amount] for i in review.items
    ]
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in [1, 2]
            )
            + "</Types>",
        )
        z.writestr(
            "_rels/.rels", relationships([("officeDocument", "xl/workbook.xml")])
        )
        z.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets><sheet name="Summary" sheetId="1" r:id="rId1"/><sheet name="Line items" sheetId="2" r:id="rId2"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            relationships([("worksheet", f"worksheets/sheet{i}.xml") for i in [1, 2]]),
        )
        z.writestr("xl/worksheets/sheet1.xml", sheet(rows, [24, 52]))
        z.writestr("xl/worksheets/sheet2.xml", sheet(items, [52, 16, 18, 18]))
    return data.getvalue()
