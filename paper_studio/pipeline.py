"""Unified pipeline: Raw Paper (DOCX/PDF/Image/TXT/JSON) -> AI/Offline JSON -> School DOCX."""
from __future__ import annotations
import json, os, re
from pathlib import Path
from . import config as C, extract as ex, fit, llm, mathconv, render, rules_parser, validate

TEMPLATE_JSON_PATH = Path(__file__).with_name("paper_template.json")


def _safe_stem(cls_r: str, sec: str, subject: str, exam: str) -> str:
    short_exam = re.sub(r"[^A-Za-z0-9]+", "_", exam).strip("_") if exam else "Paper"
    subj_clean = re.sub(r"[^A-Za-z0-9]+", "_", subject).strip("_")
    parts = [cls_r + (f"_{sec}" if sec else ""), subj_clean, short_exam]
    return "_".join(p for p in parts if p)


def process_paper(
    input_path: str | Path,
    out_dir: str | Path,
    *,
    cls: str | None = None,
    section: str = "",
    subject: str | None = None,
    exam: str = "Periodic Test III",
    session: str = "2026-27",
    mm: str | None = None,
    time_str: str | None = None,
    mode: str = "auto",              # auto | ai | offline
    provider: str = "auto",          # auto | gemini | claude
    api_key: str | None = None,
    model: str | None = None,
    vision: bool = False,
    answer_space: str = "auto",      # auto | yes | no
    page_number: bool | None = None,
    math_mode: str = "images",       # images | latex
    fit_one_page: bool = False,
    profile: str | None = None,
    out_name: str | None = None,
    no_check: bool = False,
) -> dict:
    """Run the full merged pipeline and return paths + metadata + warnings."""
    inp = Path(input_path)
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    engine_used = "json"

    if inp.suffix.lower() == ".json":
        paper = json.loads(inp.read_text("utf-8"))
        paper = validate.normalise(paper)
    else:
        extracted = ex.extract(inp, want_images=vision)
        notes.extend(extracted.notes)
        raw_text = extracted.text
        cls_g, subj_g = ex.meta_from_name(str(inp))
        tmeta = ex.meta_from_text(raw_text)

        cls_auto = tmeta.get("class") or cls_g
        cls_hint = cls or (f"{cls_auto[0]}{cls_auto[1]}" if cls_auto else "")
        subj_hint = subject or tmeta.get("subject") or subj_g or ""
        mm_hint = mm or tmeta.get("mm") or ""
        tm_hint = time_str or tmeta.get("time") or ""
        hints = {
            "class": cls_hint,
            "subject": subj_hint,
            "mm": mm_hint,
            "time": tm_hint,
            "exam": f"{exam}, {session}".strip(", "),
        }

        prov = llm.pick_provider(provider)
        if api_key and provider == "auto":
            prov = "claude" if api_key.startswith("sk-ant-") else "gemini"
        elif api_key and provider in ("gemini", "claude"):
            prov = provider

        paper = None
        if mode in ("ai", "auto") and (prov or api_key):
            try:
                tpl_str = TEMPLATE_JSON_PATH.read_text("utf-8") if TEMPLATE_JSON_PATH.exists() else "{}"
                paper = llm.structure_with_claude(
                    raw_text,
                    inp.name,
                    tpl_str,
                    hints=hints,
                    images=extracted.images,
                    model=model,
                    api_key=api_key,
                    provider=prov or "gemini",
                )
                engine_used = f"ai ({prov or 'gemini'})"
            except Exception as err:  # noqa: BLE001
                if mode == "ai":
                    raise
                notes.append(f"AI mode failed ({err}); fell back to offline rule-based parser")

        if paper is None:
            paper = rules_parser.parse(raw_text, hints)
            engine_used = "offline"

    # Apply explicit user selections (UI / CLI overrides always win)
    m = paper.setdefault("meta", {})
    if cls:
        cls_r, sec_from_cls = C.norm_class(cls)
        m["class"] = cls_r
        if section:
            m["section"] = section.strip().upper()
        elif sec_from_cls:
            m["section"] = sec_from_cls
    elif m.get("class"):
        cls_r, sec_from_cls = C.norm_class(m["class"])
        m["class"] = cls_r
        if section:
            m["section"] = section.strip().upper()
        elif sec_from_cls and not m.get("section"):
            m["section"] = sec_from_cls
    else:
        raise ValueError("Class could not be detected automatically — please select Class.")

    if subject:
        m["subject"] = C.SUBJECT_ALIASES.get(subject.lower().strip(), subject.strip())
    elif m.get("subject"):
        m["subject"] = C.SUBJECT_ALIASES.get(m["subject"].lower().strip(), m["subject"].strip())
    else:
        raise ValueError("Subject could not be detected automatically — please select Subject.")

    exam_label = f"{exam.strip()}, {session.strip()}" if (exam and session) else (exam or m.get("exam") or "Periodic Test III, 2026-27")
    m["exam"] = exam_label
    if mm:
        m["mm"] = str(mm).strip()
    if time_str:
        m["time"] = time_str.strip()

    # Fallback MM from section totals if still blank
    if not m.get("mm"):
        tot = 0
        for b in paper.get("blocks", []):
            if b.get("t") == "title":
                gm = re.search(r"=\s*(\d+)", b.get("marks", ""))
                if gm:
                    tot += int(gm.group(1))
        m["mm"] = str(tot) if tot else "20"
        notes.append(f"MM not specified — defaulted to {m['mm']}")

    if not m.get("time"):
        m["time"] = C.default_time(m["class"], m["mm"])

    # Finalise & validate JSON (normalises marks, strips LaTeX from marks, collects QA warnings)
    paper = validate.finalize(paper, inp.name, notes)

    # Safety-net Unicode -> LaTeX & inline code conversion (idempotent if AI already used $$..$$ / `..`)
    for b in paper["blocks"]:
        if "text" in b and b["t"] != "title":
            b["text"] = mathconv.mark_inline_code(mathconv.wrap_unicode_math(b["text"], m["subject"]), m["subject"])
        if b.get("t") == "mcq":
            b["options"] = [
                mathconv.mark_inline_code(mathconv.wrap_unicode_math(o, m["subject"]), m["subject"])
                for o in b["options"]
            ]

    # Combine class + section for render.py
    render_paper = json.loads(json.dumps(paper))
    if m.get("section"):
        render_paper["meta"]["class"] = f"{m['class']} {m['section']}"

    cls_r, sec_r = C.norm_class(render_paper["meta"]["class"])
    stem = Path(out_name).stem if out_name else _safe_stem(cls_r, sec_r, m["subject"], exam)
    docx_path = out_root / f"{stem}.docx"
    json_path = out_root / f"{stem}.json"

    ans_flag = False if "math" in m["subject"].lower() else {"yes": True, "no": False, "auto": None}[answer_space]
    nofooter_flag = None if page_number is None else (not page_number)
    prof_arg = None if (not profile or profile == "auto") else profile
    errs = render.build_docx(
        render_paper,
        str(docx_path),
        answer_space=ans_flag,
        compact=False,
        math_mode=math_mode,
        nofooter=nofooter_flag,
        profile=prof_arg,
    )

    pages = None
    if fit.have_soffice() and not no_check:
        info = fit.inspect(str(docx_path))
        if info and info["pages"] > 1 and fit_one_page:
            errs = render.build_docx(
                render_paper,
                str(docx_path),
                answer_space=ans_flag,
                compact=True,
                math_mode=math_mode,
                profile=prof_arg,
            )
            info = fit.inspect(str(docx_path))
        if info:
            pages = info["pages"]
            if pages > 1:
                paper["warnings"].append(f"Paper runs to {pages} pages")

    for e in errs:
        paper["warnings"].append(e)
    paper["warnings"] = list(dict.fromkeys(paper["warnings"]))

    json_path.write_text(json.dumps(paper, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "docx_path": str(docx_path),
        "json_path": str(json_path),
        "docx_name": docx_path.name,
        "json_name": json_path.name,
        "meta": paper["meta"],
        "display_subject": C.subject_with_code(cls_r, m["subject"]),
        "engine": engine_used,
        "question_count": sum(b["t"] in ("mcq", "q") for b in paper["blocks"]),
        "pages": pages,
        "warnings": paper["warnings"],
    }
