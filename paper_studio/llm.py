"""Step 2: AI structuring with Claude. Plain urllib (no SDK needed). Includes a self-repair round."""
from __future__ import annotations
import base64, json, os, re, time, urllib.error, urllib.request
from .validate import normalise, structure_errors

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("PAPER2JSON_MODEL", "claude-sonnet-4-5")

SYSTEM = r"""You convert school/board exam question papers into ONE strict JSON object (the "paper template").
Output JSON only - no markdown fences, no commentary.

TOP LEVEL
{"meta":{exam,class,section,subject,subject_code,mm,time,profile},"instructions":"","blocks":[...],"warnings":[...]}
- meta values are all strings. class in Roman numerals ("VI","X","XI"). mm = maximum marks as digits ("20"). time like "40 Minutes"/"3 Hours".
  exam e.g. "Periodic Test III, 2026-27" (add "(Set A)" if the paper is a set). section = class section if printed, else "". profile = "auto".
  Never invent values: if the paper does not print it, use "" (subject_code too).
- instructions = ALL general instructions / "Instruction:" / "Note:" lines merged into ONE clean string (numbering removed). NEVER repeat instructions inside blocks[]. "" if none.
- Do NOT put school name, "Name/Roll No" lines, page numbers or "Page 1 of 2" anywhere.

BLOCK TYPES (field "t") - use exactly these, only these fields:
 section  {text}                       "SECTION A" / "खंड-क" (keep the paper's own language/wording)
 title    {text, marks}                instruction line of a group, e.g. "Choose the correct option." with marks "(4 × 1 = 4)" ("" if not printed)
 mcq      {no, text, options[]}        options WITHOUT the (a)/(b) labels; 2-6 options
 q        {no, text, marks?, lines?, no_space?}   any other question. marks = per-question marks as string if printed ("[2]" -> "2").
                                       For written-answer questions (NOT Maths, NOT MCQ/Fill-blanks/Match/Tick/True-False), ALWAYS estimate and set integer "lines" based on expected answer length (e.g. 1-word/short=1-2, 2-mark brief=3, 3-mark short=5, 4-5 mark long=6).
                                       Set no_space=true for fill-in-the-blank, True/False, match, tick, rearrange, or Maths questions.
 sub      {text, marks?, lines?}       sub-parts "(a) ..." that belong to the preceding q (case study / multi-part). Keep the "(a)" label inside text; set "lines" for written sub-questions.
 wordbank {text}                       the box of words for fill-in-the-blanks, as printed e.g. "( Diwali, national, land )"
 match    {left[], right[]}            match-the-following; right[] may have equal or more items (extra distractors allowed) in printed order (a),(b),...
 or       {}                           the "OR" between two alternative questions (the second question repeats the same "no")
 note     {text}   passage     {text}  e.g. note "Read the passage carefully..." then passage with the passage text
 code     {lines[]}                    program code, one string per line, indentation preserved
 vmath    {pairs[[a,op,b]]}            vertical arithmetic sums for primary classes
 poem     {lines[]}                    poem/verse lines
 blank_space {twips}                   only if the paper clearly leaves a blank area (600 twips = small gap)
- Numbering: "no" is the number as printed, normalised to "N." (e.g. "Q-3" -> "3."). If the paper has unnumbered/bulleted questions, number them 1.,2.,... continuing across the paper (or restarting per section if the paper restarts).
- If a group of options has no (a)(b) labels but is clearly an MCQ, still output an mcq.
- A "section" must come before its "title"; every group of questions has a "title" block ("" marks allowed). Create a plausible title only if the paper has a heading-less group, and say so in warnings.

MATHS / SCIENCE TEXT
- ALL mathematical, physical, and chemical terms/values MUST be wrapped in $$ ... $$ TOGETHER WITH their units (e.g. $$-3\text{ cm}$$, $$25\text{ cm}^2$$, $$50\text{ m}$$, $$10\text{ kg}$$, $$4\text{ m/s}$$, $$\frac{3}{4}$$, $$x^2+5x+6=0$$, $$\mathrm{H_2SO_4}$$, $$45^\circ$$). NEVER put a number in $$...$$ and leave its unit outside.
- NEVER put marks in $$...$$! All "marks" fields (e.g. "(3 × 4 = 12)", "(20 × 1 = 20)", "3") MUST be plain text (strip $$ and \times -> × even if the raw paper had LaTeX marks).
- Convert unicode maths (², √, ½, ×, ÷, π, θ, °, →) inside formulas to LaTeX; plain prose outside formulas stays plain.
- Code or code-like words inside prose use `backticks`.
- Hindi/Sanskrit text stays in Devanagari exactly; never transliterate. Fix obvious OCR/PDF line-break damage but never change the wording or the answer options.

WARNINGS (very important - you are also the proof-reader)
Fill "warnings" with short English sentences about problems YOU detect, such as:
 spelling/factual errors in a question; a question that is impossible or ambiguous (e.g. negative displacement given as magnitude); wrong or missing options;
 class/syllabus mismatch (question too hard/easy for the stated class, or from another subject - e.g. a Python question in a Maths paper);
 heading says "(4 × 1 = 4)" but there are 5 questions; section marks do not add up to M.M.; duplicate section letters; numbering gaps; unreadable/garbled part;
 text that mentions a figure/diagram/table that is not present. Quote the question number. [] if everything is fine.
Do not silently "fix" the teacher's content - keep it as written and report the problem in warnings.
"""

EXAMPLE_HINT = "The reference template (shape only - your content comes from the paper):\n"


DEFAULT_GEMINI_MODEL = os.environ.get("PAPER2JSON_GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
VERTEX_EXPRESS_URL = "https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent"


def pick_provider(pref: str = "auto"):
    """claude | gemini | None. auto = whichever API key is set (Anthropic first)."""
    if pref in ("claude", "gemini"):
        return pref
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude"
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return "gemini"
    return None


def _http(url: str, body: dict, headers: dict, retries: int = 4) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    for a in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and a < retries - 1:
                time.sleep(2 ** (a + 1)); continue
            raise RuntimeError(f"API error {e.code}: {e.read().decode()[:300]}") from e
        except urllib.error.URLError as e:
            if a < retries - 1:
                time.sleep(2 ** (a + 1)); continue
            raise RuntimeError(f"network error: {e}") from e


def _post(body: dict, key: str, retries: int = 4) -> dict:          # Anthropic
    return _http(API_URL, body, {"x-api-key": key, "anthropic-version": "2023-06-01"}, retries)


def _post_gemini(model: str, system: str, contents: list, key: str) -> dict:
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 65536, "temperature": 0}}
    if key.startswith("AQ."):
        url = VERTEX_EXPRESS_URL.format(model=model) + "?key=" + key
        return _http(url, body, {})
    return _http(GEMINI_URL.format(model=model), body, {"x-goog-api-key": key})


def _gemini_parts(content):
    out = []
    for c in content:
        if c["type"] == "text":
            out.append({"text": c["text"]})
        else:
            out.append({"inlineData": {"mimeType": c["source"]["media_type"], "data": c["source"]["data"]}})
    return out


def parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("no JSON object in model reply")
    return json.loads(text[i:j + 1])


def build_user_content(text: str, filename: str, template_json: str, hints: dict | None, images: list[str]):
    parts = []
    for p in images[:8]:
        parts.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                      "data": base64.b64encode(open(p, "rb").read()).decode()}})
    msg = (f"{EXAMPLE_HINT}{template_json}\n\n"
           f"FILE NAME: {filename}\n"
           + (f"HEADER HINTS from a rule-based pre-parser (may be wrong): {json.dumps(hints, ensure_ascii=False)}\n" if hints else "")
           + ("The page images are attached - trust them over the extracted text where they differ.\n" if images else "")
           + f"\n=== EXTRACTED PAPER TEXT ===\n{text}\n=== END ===\n\nReturn the JSON object now.")
    parts.append({"type": "text", "text": msg})
    return parts


def structure_with_claude(text: str, filename: str, template_json: str, hints: dict | None = None,
                          images: list[str] | None = None, model: str | None = None,
                          api_key: str | None = None, max_repairs: int = 1, dry_run: bool = False,
                          provider: str = "claude"):
    """Name kept for compatibility - works with provider='claude' or 'gemini'."""
    gem = provider == "gemini"
    model = model or (DEFAULT_GEMINI_MODEL if gem else DEFAULT_MODEL)
    key = api_key or (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "") if gem
                      else os.environ.get("ANTHROPIC_API_KEY", ""))
    content = build_user_content(text, filename, template_json, hints, images or [])
    if dry_run:
        return {"provider": provider, "model": model, "system": SYSTEM, "user": [c for c in content if c["type"] == "text"]}
    if not key:
        raise RuntimeError(("GEMINI_API_KEY" if gem else "ANTHROPIC_API_KEY") + " is not set")
    history = [("user", content)]
    for attempt in range(max_repairs + 1):
        if gem:
            contents = [{"role": "user" if r == "user" else "model",
                         "parts": _gemini_parts(c) if isinstance(c, list) else [{"text": c}]} for r, c in history]
            reply = _post_gemini(model, SYSTEM, contents, key)
            try:
                out = "".join(p.get("text", "") for p in reply["candidates"][0]["content"]["parts"])
            except (KeyError, IndexError):
                out = ""
        else:
            msgs = [{"role": r, "content": c} for r, c in history]
            reply = _post({"model": model, "max_tokens": 16000, "system": SYSTEM, "messages": msgs}, key)
            out = "".join(b.get("text", "") for b in reply.get("content", []) if b.get("type") == "text")
        try:
            doc = normalise(parse_json(out))
            errs = structure_errors(doc)
        except Exception as e:                      # noqa: BLE001
            doc, errs = None, [f"reply was not valid JSON: {e}"]
        if not errs:
            return doc
        if attempt == max_repairs:
            if doc:
                doc["warnings"].append("AI output still had structure problems: " + "; ".join(errs[:5]))
                return doc
            raise RuntimeError("; ".join(errs))
        history += [("assistant", out),
                    ("user", "Your JSON had these problems:\n- " + "\n- ".join(errs[:15]) +
                     "\nReturn the corrected complete JSON object only.")]
