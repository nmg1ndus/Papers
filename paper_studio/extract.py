"""Step 1: get clean text (with math as $$LaTeX$$) out of DOCX / PDF / image / text files."""
from __future__ import annotations
import os, re, shutil, subprocess, tempfile, zipfile
from dataclasses import dataclass, field
from pathlib import Path

PANDOC_FMT = "markdown-smart-grid_tables-simple_tables-multiline_tables+pipe_tables+tex_math_dollars-raw_html-raw_attribute"


@dataclass
class Extracted:
    text: str
    kind: str                                   # docx | pdf | image | text
    notes: list = field(default_factory=list)   # extraction remarks -> go to warnings
    images: list = field(default_factory=list)  # PNG paths (only if want_images)


def _run(cmd, timeout=180):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


# ---------- text normalisation ------------------------------------------------------------
# real math = unescaped $...$ / $$...$$ (pandoc parsed OMML). Anything with \$ is literal typed text.
_REAL_MATH = re.compile(r"(?<![\\$])(\$\$.+?(?<!\\)\$\$|\$[^$\n]+?(?<!\\)\$)", re.S)
_ESC = re.compile(r"\\([\\$_.\-!#()\[\]<>+~*`|{}=:'\"&@%,;?/^])")


def normalise_md(text: str) -> str:
    """Pandoc markdown -> LLM/parser friendly text. Math is always written as $$...$$ ."""
    text = text.replace("\r", "").replace("\u00a0", " ").replace("\u200b", "").replace("\uf071", "θ").replace("\uf0d6", "√")
    parts = _REAL_MATH.split(text)
    for i, seg in enumerate(parts):
        if i % 2 == 0:                           # normal text: remove pandoc's escaping
            parts[i] = _ESC.sub(r"\1", seg)
        elif not seg.startswith("$$"):           # real inline math -> $$..$$
            parts[i] = f"$${seg[1:-1].strip()}$$"
    text = "".join(parts)
    text = re.sub(r"\{[^}\n]*\}", "", text) if "![" in text else text   # image attr blocks
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------- per-format extractors ---------------------------------------------------------
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _para_text(p) -> str:
    out = []
    for el in p.iter():
        if el.tag == _W + "t" and el.text:
            out.append(el.text)
        elif el.tag == _W + "tab":
            out.append("   ")
    return "".join(out).strip()


def _textboxes_and_headers(path: Path) -> list[str]:
    """Text inside Word text-boxes / shapes and page headers - pandoc silently drops these,
    but exam papers often keep the school name, class, subject, M.M. and time there."""
    from lxml import etree
    lines, seen = [], set()
    try:
        with zipfile.ZipFile(path) as z:
            names = ["word/document.xml"] + sorted(n for n in z.namelist() if re.match(r"word/header\d*\.xml", n))
            for n in names:
                root = etree.fromstring(z.read(n))
                paras = root.iter(_W + "p") if n != "word/document.xml" else \
                    (p for tb in root.iter(_W + "txbxContent") for p in tb.iter(_W + "p"))
                for p in paras:
                    t = _para_text(p)
                    key = (n, t)
                    if t and key not in seen:
                        seen.add(key); lines.append(t)
    except Exception:                              # noqa: BLE001
        return []
    return lines


_IMG = re.compile(r"!\[[^\]]*\]\(([^)]+)\)(?:\{[^}]*\})?")


def _docx(path: Path, want_images: bool = False, workdir: Path | None = None) -> Extracted:
    notes, media_dir = [], Path(tempfile.mkdtemp(prefix="p2j_media_"))
    r = _run(["pandoc", "-f", "docx", "-t", PANDOC_FMT, "--wrap=none", f"--extract-media={media_dir}", str(path)]) if shutil.which("pandoc") else None
    if r is None or r.returncode != 0 or not r.stdout.strip():
        try:
            import docx
            d = docx.Document(str(path))
            txt = "\n".join(p.text for p in d.paragraphs)
            for t in d.tables:
                for row in t.rows:
                    txt += "\n| " + " | ".join(c.text.strip() for c in row.cells) + " |"
            notes.append("used python-docx extractor (install pandoc for OMML equation conversion)")
        except Exception:                         # noqa: BLE001
            try:
                with zipfile.ZipFile(path) as z:
                    d_xml = z.read("word/document.xml").decode("utf-8", "ignore")
                d_xml = re.sub(r"</w:tc>", "\t", d_xml)
                d_xml = re.sub(r"<w:tab\s*/>", "   ", d_xml)
                d_xml = re.sub(r"<w:br\s*/>", "\n", d_xml)
                paras = re.findall(r"<w:p[ >].*?</w:p>", d_xml, flags=re.S)
                txt = "\n".join("".join(re.findall(r"<w:t[^>]*>([^<]*)", pr)).rstrip() for pr in paras)
                notes.append("used built-in XML docx extractor")
            except Exception as e:                # noqa: BLE001
                raise RuntimeError(f"cannot read docx: {e}") from e
    else:
        txt = r.stdout
    # embedded pictures: OCR them in place (the exam header / school banner is often an image)
    imgs, ocr_cache, n_ocr = [], {}, 0

    def repl(m):
        nonlocal n_ocr
        ref = m.group(1)
        f = Path(ref) if Path(ref).is_absolute() else media_dir / ref
        if not f.exists():
            return ""
        imgs.append(str(f))
        if f not in ocr_cache:
            try:
                ocr_cache[f] = _ocr_images([f]).strip()
            except Exception:                     # noqa: BLE001
                ocr_cache[f] = ""
        t = ocr_cache[f]
        words = re.findall(r"\w+", t)
        junk = len(words) < 4 or sum(len(w) >= 3 for w in words) / max(len(words), 1) < 0.6
        try:
            from PIL import Image
            small = min(Image.open(f).size) < 250      # logos / badges
        except Exception:                          # noqa: BLE001
            small = False
        if junk or small:                          # logo / drawing without readable text
            return "[IMAGE]"
        n_ocr += 1
        return "\n" + t + "\n"

    txt = _IMG.sub(repl, txt)
    boxed = _textboxes_and_headers(path)
    if boxed:                                      # header block goes first, like on the printed page
        txt = "\n\n".join(boxed) + "\n\n" + txt
        notes.append(f"{len(boxed)} line(s) read from text boxes/headers")
    if imgs:
        notes.append(f"{len(imgs)} embedded image(s); text read by OCR from {n_ocr} of them - verify header details"
                     if n_ocr else f"{len(imgs)} embedded image(s) (logos/figures) not converted to text")
    out = Extracted(normalise_md(txt), "docx", notes, [x for x in dict.fromkeys(imgs)][:6] if want_images else [])
    if not want_images:
        shutil.rmtree(media_dir, ignore_errors=True)
    return out


def _ocr_langs() -> str:
    r = _run(["tesseract", "--list-langs"])
    langs = set(r.stdout.split()) if r.returncode == 0 else set()
    use = [l for l in ("eng", "hin", "san") if l in langs]
    return "+".join(use) or "eng"


def _render_pages(path: Path, outdir: Path, dpi: int) -> list[Path]:
    _run(["pdftoppm", "-r", str(dpi), "-png", str(path), str(outdir / "p")])
    return sorted(outdir.glob("p*.png"))


def _ocr_images(pngs) -> str:
    lang, out = _ocr_langs(), []
    for p in pngs:
        r = _run(["tesseract", str(p), "-", "-l", lang, "--psm", "6"])
        out.append(r.stdout)
    return "\n\n".join(out)


def _pdf(path: Path, want_images: bool, workdir: Path) -> Extracted:
    notes = []
    if shutil.which("pdftotext"):
        r = _run(["pdftotext", "-layout", str(path), "-"])
        txt = r.stdout if r.returncode == 0 else ""
    else:
        try:
            from pypdf import PdfReader
            txt = "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)
        except Exception:
            txt = ""
    pngs = []
    if len(re.sub(r"\s", "", txt)) < 120:        # scanned / image-only PDF
        pngs = _render_pages(path, workdir, 200)
        txt = _ocr_images(pngs)
        notes.append("scanned PDF - text came from OCR, please verify")
    elif want_images:
        pngs = _render_pages(path, workdir, 110)
    if re.search(r"[\u2200-\u22ff\u0370-\u03ff]|\bfrac\b", txt):
        notes.append("PDF contains maths symbols - formulas may not be perfect LaTeX (use --vision for best result)")
    return Extracted(normalise_md(txt), "pdf", notes, [str(p) for p in pngs[:8]] if want_images else [])


def _image(path: Path) -> Extracted:
    return Extracted(normalise_md(_ocr_images([path])), "image",
                     ["image input - text came from OCR, please verify"], [str(path)])


def extract(path: str | Path, want_images: bool = False) -> Extracted:
    path = Path(path)
    ext = path.suffix.lower()
    work = Path(tempfile.mkdtemp(prefix="p2j_"))
    try:
        if ext in (".docx", ".dotx"):
            return _docx(path, want_images, work)
        if ext in (".odt", ".rtf"):
            r = _run(["pandoc", "-t", PANDOC_FMT, "--wrap=none", str(path)])
            return Extracted(normalise_md(r.stdout), "docx")
        if ext == ".pdf":
            return _pdf(path, want_images, work)
        if ext in (".png", ".jpg", ".jpeg", ".webp"):
            return _image(path)
        if ext in (".txt", ".md"):
            return Extracted(normalise_md(path.read_text("utf-8", "ignore")), "text")
        if ext == ".doc":
            raise RuntimeError("legacy .doc is not supported - save it as .docx first")
        raise RuntimeError(f"unsupported file type: {ext}")
    finally:
        if not want_images:
            shutil.rmtree(work, ignore_errors=True)


# ---- filename & header metadata helpers ----
_SUBJ_KEYS = [
    'social science', 'physical education', 'business studies', 'information technology',
    'general knowledge', 'computer science', 'computer', 'mathematics', 'maths', 'math',
    'science', 'sanskrit', 'english', 'hindi', 'physics', 'chemistry', 'biology',
    'accountancy', 'economics', 'e.v.s.', 'e.v.s', 'evs', 'g.k.', 'g.k', 'gk', 'sst', 'it',
]

def _find_subject(s):
    from . import config as C
    for key in _SUBJ_KEYS:
        pat = r'(?<![A-Za-z])' + re.escape(key).replace(r'\ ', r'[_\s-]*') + r'(?![A-Za-z])'
        if re.search(pat, s, re.I):
            return C.SUBJECT_ALIASES.get(key.lower(), key.title())
    return None

def meta_from_name(path):
    """Guess class/subject from file names like Class_7_Computer_..., VII_Maths.docx, 11th-Physics.pdf"""
    from . import config as C
    base = os.path.splitext(os.path.basename(path))[0]
    base = re.sub(r'^[0-9a-f]{8}-', '', base)                       # chat-attachment prefix
    subj = _find_subject(base)
    # Remove tokens that contain misleading Roman/digit numbers (PT-3, P.T.III, E.V.S, Set A, (1), 30_Marks)
    clean = re.sub(r'P\.?\s*T\.?\s*[-–_]?\s*(?:III|II|I|3|2|1)\b', ' ', base, flags=re.I)
    clean = re.sub(r'\bE\.?V\.?S\.?\b|\bG\.?K\.?\b', ' ', clean, flags=re.I)
    clean = re.sub(r'\bSET\s*[-–_]?\s*[A-D1-4]\b', ' ', clean, flags=re.I)
    clean = re.sub(r'\b\d+\s*marks?\b|\(\d+\)', ' ', clean, flags=re.I)
    clean = re.sub(r'\bDOC-\d{8}-WA\d+\b', ' ', clean, flags=re.I)
    cls = None
    m = (re.search(r'class[_\s.\-–]*(\d{1,2})(?:st|nd|rd|th)?[_\s.\-–]*([A-F])?(?![0-9a-z])', clean, re.I)
         or re.search(r'class[_\s.\-–]*(XII|XI|X|IX|VIII|VII|VI|IV|V|III|II|I)[_\s.\-–]*([A-F])?(?![A-Za-z])', clean, re.I)
         or re.search(r'(?<![0-9A-Za-z])(\d{1,2})(?:st|nd|rd|th)[_\s.\-–]*([A-F])?(?![0-9a-z])', clean, re.I)
         or re.search(r'(?<![A-Za-z])(XII|XI|X|IX|VIII|VII|VI|IV|V|III|II|I)(?![A-Za-z])', clean))
    try:
        if m:
            sec = m.group(2) if m.lastindex and m.lastindex >= 2 and m.group(2) else ''
            cls = C.norm_class(m.group(1) + sec)
    except Exception:
        cls = None
    return cls, subj

def meta_from_text(text):
    """Extract class, subject, mm, time from the top header lines of the raw paper."""
    from . import config as C
    head = '\n'.join([l.strip() for l in text.splitlines() if l.strip()][:12])
    cls = None
    # Look for explicit "Class: V", "Class - 2nd", "CLASS – 3.B.", "CLASS-11th", "Science (Class 4)"
    m = (re.search(r'\bclass\s*[:\-–.]*\s*(\d{1,2})(?:st|nd|rd|th)?\s*[.\- ]*\s*([A-F])?(?![0-9a-z])', head, re.I)
         or re.search(r'\bclass\s*[:\-–.]*\s*(XII|XI|X|IX|VIII|VII|VI|IV|V|III|II|I)\b(?:\s*[.\- ]*\s*([A-F])\b)?', head, re.I))
    if m:
        try:
            sec = m.group(2) if m.lastindex >= 2 and m.group(2) else ''
            cls = C.norm_class(m.group(1) + sec)
        except Exception:
            cls = None

    subj = None
    sm = re.search(r'\bsub(?:ject)?\s*[:\-–.]*\s*([A-Za-z. ()]+?)(?:\s{2,}|\||M\.?M|Time|SET|\n|$)', head, re.I)
    if sm:
        subj = _find_subject(sm.group(1))
    if not subj:
        subj = _find_subject(head)

    mm = None
    mm_m = re.search(r'(?:M\.?\s*M\.?|Max(?:imum)?\s*Marks?)\s*[:\-–.]*\s*(\d{1,3})\b', head, re.I)
    if mm_m:
        mm = mm_m.group(1)

    tm = None
    tm_m = re.search(r'\bTime(?:\s*Allowed)?\s*[:\-–.]*\s*(\d+\s*(?:min(?:utes?)?|hrs?|hours?))', head, re.I)
    if tm_m:
        raw_t = tm_m.group(1).strip().lower()
        n = re.search(r'\d+', raw_t).group(0)
        if 'min' in raw_t:
            tm = f'{n} Minutes'
        else:
            tm = '1 Hour' if n == '1' else f'{n} Hours'

    return {'class': cls, 'subject': subj, 'mm': mm, 'time': tm}
