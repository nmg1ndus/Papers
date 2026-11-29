#!/usr/bin/env python3
"""Unified CLI for Vihan Paper Studio (Raw Paper / Folder / ZIP -> JSON + School DOCX)."""
from __future__ import annotations
import argparse, csv, shutil, tempfile, zipfile
from pathlib import Path
from paper_studio.pipeline import process_paper

SUPPORTED = {".docx", ".dotx", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md", ".json"}


def _collect(inputs, tmp: Path) -> list[Path]:
    files = []
    for raw in inputs:
        p = Path(raw)
        if p.suffix.lower() == ".zip":
            d = tmp / p.stem
            with zipfile.ZipFile(p) as z:
                z.extractall(d)
            p = d
        if p.is_dir():
            files.extend(f for f in sorted(p.rglob("*")) if f.is_file() and f.suffix.lower() in SUPPORTED and not f.name.startswith(("~$", ".")))
        elif p.exists():
            files.append(p)
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description="Vihan Paper Studio — Rough Paper -> AI/Offline JSON -> School DOCX")
    ap.add_argument("inputs", nargs="+", help="Rough paper file(s), folder(s), or .zip archive")
    ap.add_argument("-o", "--out", default="output", help="Output folder")
    ap.add_argument("--class", dest="cls", help="Class (1-12 or I-XII, e.g. 10 or 7A)")
    ap.add_argument("--section", default="", help="Optional section (A, B, C...)")
    ap.add_argument("--subject", help="Subject name")
    ap.add_argument("--exam", default="Periodic Test III", help="Exam name (e.g. 'Periodic Test I', 'Half Yearly Examination', 'Annual Examination')")
    ap.add_argument("--session", default="2026-27", help="Academic session (e.g. 2026-27)")
    ap.add_argument("--mm", help="Maximum marks (e.g. 20, 30, 80)")
    ap.add_argument("--time", dest="time_str", help="Time allowed (e.g. '40 Minutes', '3 Hours')")
    ap.add_argument("--mode", choices=["auto", "ai", "offline"], default="auto")
    ap.add_argument("--provider", choices=["auto", "gemini", "claude"], default="auto")
    ap.add_argument("--model", default=None)
    ap.add_argument("--vision", action="store_true", help="Send page images to AI (for scanned PDFs)")
    ap.add_argument("--answer-space", choices=["auto", "yes", "no"], default="auto")
    ap.add_argument("--page-number", action="store_true", default=None, help="Show page numbers in footer")
    ap.add_argument("--math", choices=["images", "latex"], default="images")
    ap.add_argument("--fit-one-page", action="store_true")
    ap.add_argument("--no-check", action="store_true")
    ap.add_argument("--zip", dest="zip_name", help="Also bundle all generated DOCX files into a ZIP")
    a = ap.parse_args(argv)

    tmp = Path(tempfile.mkdtemp(prefix="vps_cli_"))
    try:
        files = _collect(a.inputs, tmp)
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        rows, done_docx = [], []
        for idx, f in enumerate(files, 1):
            try:
                res = process_paper(
                    f, out,
                    cls=a.cls, section=a.section, subject=a.subject,
                    exam=a.exam, session=a.session, mm=a.mm, time_str=a.time_str,
                    mode=a.mode, provider=a.provider, model=a.model, vision=a.vision,
                    answer_space=a.answer_space, page_number=a.page_number, math_mode=a.math,
                    fit_one_page=a.fit_one_page, no_check=a.no_check,
                )
                done_docx.append(Path(res["docx_path"]))
                rows.append([f.name, "ok", res["engine"], res["meta"]["class"], res["display_subject"],
                             res["meta"]["exam"], res["meta"]["mm"], res["question_count"],
                             len(res["warnings"]), " | ".join(res["warnings"])])
                print(f"[{idx}/{len(files)}] OK   {res['docx_name']}  ({res['engine']}, {res['question_count']} Qs, {len(res['warnings'])} warnings)")
            except Exception as err:  # noqa: BLE001
                rows.append([f.name, "FAILED", "", "", "", "", "", 0, 0, str(err)])
                print(f"[{idx}/{len(files)}] FAIL {f.name}: {err}")

        with open(out / "_report.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["input_file", "status", "engine", "class", "subject", "exam", "mm", "questions", "n_warnings", "warnings"])
            w.writerows(rows)

        if a.zip_name and done_docx:
            zp = out / a.zip_name
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for d in done_docx:
                    z.write(d, d.name)
            print("ZIP ", zp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
