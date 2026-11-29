"""Step 3: normalise the JSON to the template schema and detect teacher/AI mistakes -> warnings."""
from __future__ import annotations
import re
from pathlib import Path

BLOCK_FIELDS = {          # type -> (required, optional)
    "section":     ({"text"}, set()),
    "title":       ({"text"}, {"marks"}),
    "mcq":         ({"no", "text", "options"}, {"marks"}),
    "q":           ({"no", "text"}, {"marks", "lines", "no_space"}),
    "sub":         ({"text"}, {"marks", "lines"}),
    "wordbank":    ({"text"}, set()),
    "match":       ({"left", "right"}, set()),
    "or":          (set(), set()),
    "code":        ({"lines"}, set()),
    "note":        ({"text"}, set()),
    "passage":     ({"text"}, set()),
    "vmath":       ({"pairs"}, set()),
    "poem":        ({"lines"}, set()),
    "blank_space": ({"twips"}, set()),
}
META_KEYS = ["exam", "class", "section", "subject", "subject_code", "mm", "time", "profile"]
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
         "IX": 9, "X": 10, "XI": 11, "XII": 12}
TITLE_MARKS = re.compile(r"(\d+)\s*[×xX*]\s*(\d+)\s*=\s*(\d+)")


def class_to_int(v: str):
    v = re.sub(r"(st|nd|rd|th)$", "", str(v).strip(), flags=re.I).upper()
    if v.isdigit():
        return int(v)
    return ROMAN.get(v)


def to_roman(v: str) -> str:
    n = class_to_int(v)
    inv = {b: a for a, b in ROMAN.items()}
    return inv.get(n, str(v).strip())


def normalise(doc: dict) -> dict:
    """Force the exact shape of paper_template.json (all meta keys, string marks, list warnings)."""
    meta = doc.get("meta") or {}
    meta = {k: ("" if meta.get(k) is None else str(meta.get(k)).strip()) for k in META_KEYS}
    meta["profile"] = meta["profile"] or "auto"
    if meta["class"]:
        meta["class"] = to_roman(meta["class"])
    blocks = []
    for b in doc.get("blocks") or []:
        if not isinstance(b, dict) or b.get("t") not in BLOCK_FIELDS:
            continue
        b = dict(b)
        if "marks" in b and b["marks"] is not None:
            mk = str(b["marks"]).replace("$$", "").replace("\\times", "×").replace("\\,", " ").strip()
            b["marks"] = re.sub(r"\s+", " ", mk)
        elif "marks" in b:
            del b["marks"]
        if b["t"] == "mcq":
            b["options"] = [re.sub(r"^\(?([a-dA-D]|[कखगघअबसद])[).]\s*", "", str(o)).strip() for o in b.get("options", [])]
        blocks.append(b)
    return {"meta": meta, "instructions": str(doc.get("instructions") or "").strip(),
            "blocks": blocks, "warnings": [str(w) for w in (doc.get("warnings") or [])]}


def structure_errors(doc: dict) -> list[str]:
    """Hard errors (schema violations). Used to trigger an LLM repair round."""
    errs = []
    if not doc.get("blocks"):
        errs.append("blocks[] is empty")
    for i, b in enumerate(doc.get("blocks", [])):
        req, opt = BLOCK_FIELDS[b["t"]]
        miss = [k for k in req if k not in b]
        extra = [k for k in b if k not in req | opt | {"t"}]
        if miss:
            errs.append(f"block {i} ({b['t']}): missing {miss}")
        if extra:
            errs.append(f"block {i} ({b['t']}): unexpected fields {extra}")
        if b["t"] == "mcq" and not (2 <= len(b.get("options", [])) <= 6):
            errs.append(f"block {i}: mcq needs 2-6 options, has {len(b.get('options', []))}")
        if b["t"] == "match" and (not b.get("left") or len(b.get("right", [])) < len(b.get("left", []))):
            errs.append(f"block {i}: match needs non-empty left[] and right[] with at least as many items")
    return errs


def semantic_warnings(doc: dict, filename: str = "") -> list[str]:
    """Soft problems a teacher should look at before printing."""
    w, meta, blocks = [], doc["meta"], doc["blocks"]
    for k, label in (("class", "class"), ("subject", "subject"), ("mm", "maximum marks"), ("time", "time")):
        if not meta.get(k):
            w.append(f"Header: {label} not found in the paper")

    # ---- class in file name vs class in header
    m = re.search(r"(?:class|cl)[\s_\-]*([ivx]+|\d{1,2})|^([ivx]+)_", Path(filename).stem, re.I)
    if m and meta.get("class"):
        fc, mc = class_to_int(m.group(1) or m.group(2)), class_to_int(meta["class"])
        if fc and mc and fc != mc:
            w.append(f"Class mismatch: file name says class {fc} but paper header says class {mc}")

    # ---- duplicate sections
    secs = [b["text"].strip().upper() for b in blocks if b["t"] == "section"]
    for s in {s for s in secs if secs.count(s) > 1}:
        w.append(f"Duplicate section heading: {s}")

    # ---- per-title group checks (count + marks)
    grand, group = 0, None

    def lab(g):
        return (g["sec"] + " - " if g["sec"] != "-" else "") + f"'{g['title'][:40]}'"

    def close(g):
        nonlocal grand
        if not g or not g["parsed"]:
            return
        n, m, t = g["parsed"]
        grand += t
        if g["units"] and g["units"] not in (n, m):      # "(4 x 1 = 4)" and "[1x4=4]" both occur
            w.append(f"{lab(g)}: heading says {n} questions but {g['units']} found")
        if g["marks"] and g["marks"] != t:
            w.append(f"{lab(g)}: heading says {t} marks but questions add up to {g['marks']}")

    sec, in_or, last_q = "", False, None
    for b in blocks:
        t = b["t"]
        if t == "section":
            close(group); group = None; sec = b["text"]
        elif t == "title":
            close(group)
            mm = TITLE_MARKS.search(b.get("marks", "") + " " + b["text"])
            group = {"sec": sec or "-", "title": b["text"], "units": 0, "marks": 0,
                     "parsed": tuple(map(int, mm.groups())) if mm else None}
        elif t == "or":
            in_or = True
        elif t in ("mcq", "q", "match"):
            if t == "match":
                u = len(b.get("left", []))
            else:
                u = 0 if in_or else 1
            in_or = False
            if group:
                group["units"] += u
                if t != "match" and u and b.get("marks", "").isdigit():
                    group["marks"] += int(b["marks"])
                elif t == "match":
                    group["marks"] += u * (group["parsed"][1] if group["parsed"] else 1)
            last_q = b if t == "q" else None
        elif t == "sub" and last_q and last_q.get("marks", "").isdigit():
            pass
    close(group)

    # ---- sub-question marks vs parent
    parent, acc = None, 0
    for b in blocks + [{"t": "end"}]:
        if b["t"] == "sub" and parent is not None and b.get("marks", "").isdigit():
            acc += int(b["marks"])
        else:
            if parent is not None and acc and parent.get("marks", "").isdigit() and acc != int(parent["marks"]):
                w.append(f"Q{parent['no']} carries {parent['marks']} marks but its parts add up to {acc}")
            parent, acc = (b if b["t"] == "q" else None), 0

    # ---- total marks vs header
    if grand and meta.get("mm", "").isdigit() and grand != int(meta["mm"]):
        w.append(f"Total marks mismatch: section headings add up to {grand} but paper says M.M. {meta['mm']}")

    # ---- numbering (global 1..N or restarting per section)
    nums, per_sec, cur = [], [], []
    seen_or = False
    for b in blocks:
        if b["t"] == "section":
            per_sec.append(cur); cur = []
        elif b["t"] == "or":
            seen_or = True
        elif b["t"] in ("mcq", "q") and b.get("no"):
            n = re.sub(r"\D", "", b["no"])
            if n and not seen_or:
                nums.append(int(n)); cur.append(int(n))
            seen_or = False
    per_sec.append(cur)
    glob_ok = nums == list(range(nums[0], nums[0] + len(nums))) if nums else True
    sec_ok = all(s == list(range(1, len(s) + 1)) for s in per_sec if s)
    if not (glob_ok or sec_ok):
        w.append(f"Question numbering looks irregular: {nums}")

    # ---- empty/suspicious content
    for i, b in enumerate(blocks):
        if b["t"] in ("q", "mcq", "sub") and len(b["text"].strip()) < 1:
            w.append(f"Block {i} ({b['t']} {b.get('no', '')}) has almost no text")
        if b["t"] == "mcq" and len(set(map(str.lower, b["options"]))) < len(b["options"]):
            w.append(f"MCQ {b.get('no', '')} has duplicate options")
    return w


def finalize(doc: dict, filename: str = "", extra: list[str] | None = None) -> dict:
    doc = normalise(doc)
    doc["warnings"] = list(dict.fromkeys(doc["warnings"] + (extra or []) + semantic_warnings(doc, filename)))
    return doc
