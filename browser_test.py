"""Exercise the dashboard and inspect the contents of real downloads."""

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

import httpx
from playwright.sync_api import sync_playwright

from benchmark import raster
from samples import sample


def check(p, tmp):
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(15000)
    p.goto("http://127.0.0.1:8002")
    p.wait_for_selector("#vendor")
    p.wait_for_function("document.querySelector('#scan').naturalWidth>0")
    assert p.input_value("#number") == "INV-1048"
    p.focus("#number")
    p.wait_for_selector("#outline")
    p.screenshot(path="docs/dashboard.png", full_page=True)
    p.fill("#vendor", "Review & Supply")
    p.fill("#total", "111")
    assert "differs" in p.inner_text("#checks")
    p.fill("#total", "388.80")
    p.click("#itemsTab")
    assert p.locator(".item").count() == 3
    p.click("#add")
    p.locator(".item button").last.click()
    p.check("#approve")
    for fmt in ["xlsx", "csv", "json"]:
        p.select_option("#format", fmt)
        with p.expect_download() as d:
            p.click("#save")
        path = d.value.path()
        if fmt == "xlsx":
            with ZipFile(path) as z:
                assert z.testzip() is None
                assert b"Review &amp; Supply" in z.read("xl/worksheets/sheet1.xml")
                assert b"Task lamp" in z.read("xl/worksheets/sheet2.xml")
        if fmt == "csv":
            with path.open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
                assert len(rows) == 3 and rows[0]["vendor"] == "Review & Supply"
        if fmt == "json":
            record = json.loads(path.read_text(encoding="utf-8"))
            assert (
                record["reviewed"] and record["fields"]["vendor"] == "Review & Supply"
            )
    pdf = tmp / "two.pdf"
    pdf.write_bytes(sample(pages=2))
    scan = tmp / "receipt.png"
    scan.write_bytes(raster(sample("Receipt")))
    p.set_input_files("#files", [pdf, scan])
    p.wait_for_function("document.querySelector('#queue').options.length===3")
    p.click("#next")
    p.click("#textTab")
    assert "Delivery notes" in p.inner_text("#text")
    p.select_option("#queue", "2")
    assert p.input_value("#kind") == "Receipt"
    p.select_option("#queue", "0")
    assert p.input_value("#vendor") == "Review & Supply"
    p.set_viewport_size({"width": 390, "height": 844})
    assert p.evaluate("document.body.scrollWidth") <= 390
    assert not errors, errors


if __name__ == "__main__":
    proc = subprocess.Popen([sys.executable, "app.py"])
    try:
        for i in range(100):
            if proc.poll() is not None:
                raise RuntimeError("Server failed to start")
            try:
                if httpx.get(
                    "http://127.0.0.1:8002/api/status", trust_env=False
                ).is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
            browser = pw.chromium.launch(
                executable_path=os.getenv("CHROME_BIN"), args=["--disable-gpu"]
            )
            try:
                check(
                    browser.new_page(viewport={"width": 1400, "height": 1040}),
                    Path(tmp),
                )
            finally:
                browser.close()
    finally:
        proc.terminate()
        proc.wait()
