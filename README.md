# DocuVision

Local document extraction and review by [INZAMAM428](https://github.com/INZAMAM428).

Read invoices, receipts and purchase orders from PDFs or images. Click a field to see the line it came from, correct mistakes and export the reviewed record to Excel, CSV or JSON.

![DocuVision highlighting a source line next to the editable invoice fields](docs/dashboard.png)

## Start on Windows

1. Install Python 3.12 and make the `python` command available in your terminal.
2. [Download the project](https://github.com/INZAMAM428/DocuVision/archive/refs/heads/main.zip), extract it and double-click **Start-Windows.cmd**. The launcher creates a local virtual environment and installs Python dependencies. Initial setup requires internet access.
3. When the terminal shows the server is ready, open [http://127.0.0.1:8002](http://127.0.0.1:8002). Press Ctrl+C in the terminal to stop it.

The sample and PDFs with a usable text layer work immediately. For image files and scanned pages, install **Tesseract OCR** with English language data separately. The app looks on PATH and in the usual Windows Tesseract-OCR folders. To choose another location, set the executable path in PowerShell before starting the app.

```powershell
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
.\Start-Windows.cmd
```

## Manual setup

On macOS or Linux, install Tesseract with English data if needed. Run these commands inside the project directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

For manual Windows setup, create the environment with `python -m venv .venv` and run `.venv\Scripts\python.exe` in place of `python` for installation, launch and tests.

## Walkthrough

- The workspace starts with an original sample invoice. Select **Document number** to highlight its source. Try changing the total from 388.80 to 380.00 to trigger a discrepancy.
- Add up to eight files per tab. Each upload accepts a PDF with up to 12 pages or one JPEG, PNG, BMP or WebP image. Limits are 16 MB per file and 20 megapixels per uploaded image.
- Switch between documents and pages. Turn on **Force OCR for PDFs** before uploading a file if its existing text layer is incomplete.
- Compare **Fields**, **Line items** and **Page text**. Check vendor, customer, document ID, dates, currency, subtotal, tax and total. Add, correct or delete table rows.
- Mark the record reviewed when satisfied. Further edits return it to draft status. The arithmetic checks compare quantity × price against each line amount, line sums against subtotal, and subtotal plus tax against total. Shipping, discounts and rounding can require manual interpretation.
- Export the selected document. Excel separates the summary and line items. CSV repeats summary fields for each row. JSON preserves the original extraction, line coordinates, text, review status, corrections and warnings. Page and line references in JSON start at zero.

## Processing pipeline

| Stage | Implementation |
| --- | --- |
| Page ingestion | PDFium renders previews. pdfplumber retrieves native words. Pages with fewer than 18 extracted characters fall back to OCR. |
| Recognition | Tesseract runs locally on grayscale pages. Word coordinates are normalized and merged into source lines. |
| Classification | TF-IDF unigrams and bigrams feed logistic regression trained at startup on 24 short, authored examples. The categories are invoice, receipt, purchase order and other. |
| Extraction | Label patterns capture fields and detect rows ending with quantity, unit price and amount. The app stores the page and bounding rectangle for review. |
| Verification | Browser-side validation flags missing values and inconsistent totals. User edits are kept separately from the original values in the JSON export. |

OCR percentages are averages of Tesseract word scores for the source line. They do not measure whether a value was assigned to the correct field. Native PDF text has no OCR score. The classifier score in JSON is the highest class probability before applying the fallback threshold.

## Evaluation

[Recorded benchmark](benchmark.json) on three original synthetic documents, each supplied as a native PDF and as a raster image of the same page.

| Check | Observed |
| --- | ---: |
| Document class | 6 / 6 |
| Exact labeled fields | 50 / 50 |
| Exact line items | 18 / 18 |

All six inputs share one clean layout. These are regression results for the included examples. They cannot establish accuracy on unseen templates, mobile photos or real business records. The tests separately cover a narrow PKR receipt, date disambiguation, missing fields, a two-page PDF, damaged inputs, forced OCR, upload limits and spreadsheet serialization.

To reproduce from an activated environment, install Tesseract and its English data, then run the following.

```bash
python -m unittest -v
python benchmark.py
```

The optional end-to-end test launches a temporary server on port 8002, opens Chromium, checks corrections, reads all three downloads, uploads multiple files, navigates pages, and checks mobile width. Stop any existing DocuVision server first. The test updates docs/dashboard.png from the sample.

```bash
python -m pip install playwright
python -m playwright install chromium
python browser_test.py
```

## API

While the server runs, see [interactive API documentation](http://127.0.0.1:8002/docs). To process a local file from a terminal, use the multipart endpoint.

```bash
curl -F "file=@invoice.pdf" http://127.0.0.1:8002/api/extract
```

Use `curl.exe` in Windows PowerShell. Add `?force_ocr=true` to process every PDF page with OCR. The extraction response includes base64 previews. Avoid logging it for sensitive files.

## Boundaries

DocuVision is a single-user loopback app. It does not call a cloud document service or keep a document database. The upload framework may temporarily spool files to disk. Preview images and edits are held in the browser tab. Export before refreshing or closing. Keep the server off public networks and use trusted documents.

The extractor is designed for upright, printed English documents with labeled fields, decimal points and simple item rows. Handwriting, multilingual text, cropped pages, complex layouts, multiple independent invoices in one PDF and unlabelled vendor names can require manual entry. Review every field before relying on the result.
