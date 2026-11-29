```python
"""Vihan Paper Studio — Web App (FastAPI) for uploading rough papers and downloading school-format DOCX + JSON."""
from __future__ import annotations
import os, shutil, tempfile, uuid
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from paper_studio import config as C
from paper_studio.pipeline import process_paper

BASE_DIR = Path(__file__).resolve().parent
JOBS_DIR = Path(tempfile.gettempdir()) / "vihan_paper_studio_jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Paper Studio", version="2.0.0")


@app.get("/", response_class=HTMLResponse)
def index():
    return (BASE_DIR / "web" / "index.html").read_text("utf-8")


@app.get("/api/options")
def get_options():
    return {
        "classes": list(C.ROMAN.values()),
        "subjects": C.SUBJECTS_LIST,
        "exams": C.EXAMS,
        "sessions": C.SESSIONS,
        "has_gemini_key": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "has_claude_key": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


@app.post("/api/generate")
async def generate_paper(
    file: UploadFile = File(...),
    cls: str = Form(""),
    section: str = Form(""),
    subject: str = Form(""),
    custom_subject: str = Form(""),
    exam: str = Form("Periodic Test III"),
    session: str = Form("2026-27"),
    mm: str = Form(""),
    time_str: str = Form(""),
    mode: str = Form("auto"),
    provider: str = Form("gemini"),
    api_key: str = Form(""),
    answer_space: str = Form("auto"),
    page_number: bool = Form(False),
    fit_one_page: bool = Form(False),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please upload a rough paper file.")

    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_DIR / job_id
    in_dir = job_dir / "in"
    out_dir = job_dir / "out"
    in_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(file.filename).name
    in_path = in_dir / safe_name
    in_path.write_bytes(await file.read())

    chosen_subject = custom_subject.strip() if subject == "__custom__" else subject.strip()

    try:
        res = process_paper(
            in_path,
            out_dir,
            cls=cls.strip() or None,
            section=section.strip(),
            subject=chosen_subject or None,
            exam=exam.strip(),
            session=session.strip(),
            mm=mm.strip() or None,
            time_str=time_str.strip() or None,
            mode=mode,
            provider=provider,
            api_key=api_key.strip() or None,
            answer_space=answer_space,
            page_number=page_number,
            fit_one_page=fit_one_page,
        )
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(job_dir, ignore_errors=True)
        print(f"[Paper Studio Error] {exc}", flush=True)
        raise HTTPException(status_code=422, detail="Unable to process the uploaded file.") from exc

    return {
        "job_id": job_id,
        "docx_name": res["docx_name"],
        "json_name": res["json_name"],
        "docx_url": f"/api/download/{job_id}/docx",
        "json_url": f"/api/download/{job_id}/json",
        "meta": res["meta"],
        "display_subject": res["display_subject"],
        "engine": res["engine"],
        "question_count": res["question_count"],
        "pages": res["pages"],
        "warnings": res["warnings"],
    }


@app.get("/api/download/{job_id}/{kind}")
def download_file(job_id: str, kind: str):
    if not job_id.isalnum() or kind not in ("docx", "json"):
        raise HTTPException(status_code=400, detail="Invalid download request.")
    out_dir = JOBS_DIR / job_id / "out"
    if not out_dir.exists():
        raise HTTPException(status_code=404, detail="Job expired or not found.")
    matches = list(out_dir.glob(f"*.{kind}"))
    if not matches:
        raise HTTPException(status_code=404, detail="Generated file not found.")
    target = matches[0]
    media = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if kind == "docx"
        else "application/json"
    )
    return FileResponse(path=target, filename=target.name, media_type=media)


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
```
