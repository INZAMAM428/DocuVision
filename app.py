from pathlib import Path
from threading import Semaphore

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import TYPES, extract, tesseract
from exports import Review, workbook
from samples import sample

app = FastAPI(title="DocuVision", version="1.0.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
slots = Semaphore(2)


@app.middleware("http")
async def local(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("origin") not in (
            None,
            str(request.base_url).rstrip("/"),
        ):
            return JSONResponse({"detail": "Use the local dashboard."}, 403)
        if int(request.headers.get("content-length", "0")) > 17 * 1024 * 1024:
            return JSONResponse({"detail": "File too large. Use 16 MB or less."}, 413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/status")
def status():
    return {"ocr": bool(tesseract()), "types": TYPES}


@app.get("/api/sample")
def demo():
    return extract(sample(), "Northline-1048.pdf")


@app.get("/api/sample.pdf")
def download():
    return Response(
        sample(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=Northline-1048.pdf"},
    )


@app.post("/api/extract")
def upload(file: UploadFile, force_ocr: bool = False):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Already processing two files. Retry shortly.")
    try:
        return extract(
            file.file.read(16 * 1024 * 1024 + 1), file.filename or "Document", force_ocr
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)[:240]) from exc
    except Exception as exc:
        raise HTTPException(
            400, "Cannot read this file. Use an unlocked PDF, PNG, JPEG, BMP or WebP."
        ) from exc
    finally:
        slots.release()


@app.post("/api/workbook")
def export(review: Review):
    return Response(
        workbook(review),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=DocuVision.xlsx"},
    )


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8002)
