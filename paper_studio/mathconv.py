"""Convert Unicode maths/chemistry (H₂SO₄, x², √2, 135°, →, ...) into $$LaTeX$$ spans.
The LLM path already returns $$..$$; this is the fallback for the rule-based path."""
import re

SUB = dict(zip('₀₁₂₃₄₅₆₇₈₉₊₋', '0123456789+-'))
SUP = dict(zip('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻', '0123456789+-'))
SYM = {'√': r'\sqrt', '×': r'\times', '÷': r'\div', '°': r'^{\circ}', '→': r'\rightarrow', '⇌': r'\rightleftharpoons',
       '−': '-', '–': '-', 'π': r'\pi', 'θ': r'\theta', 'α': r'\alpha', 'β': r'\beta', 'γ': r'\gamma', 'Δ': r'\Delta',
       'μ': r'\mu', 'λ': r'\lambda', 'ω': r'\omega', 'ρ': r'\rho', 'σ': r'\sigma', 'ε': r'\epsilon', 'Ω': r'\Omega',
       '≥': r'\geq', '≤': r'\leq', '≠': r'\neq', '∞': r'\infty', '≈': r'\approx', '±': r'\pm', '∠': r'\angle ',
       '∴': r'\therefore ', '·': r'\cdot '}
TRIG = set(SUB) | set(SUP) | set('√°→⇌≥≤≠∞≈±∠πθαβγΔμλωρσεΩ')
OPS = {'+', '=', '−', '-', '–', '×', '÷', '→', '⇌', '/', '·', '≥', '≤', '≠', '≈', '±'}
MATH_SUBJECTS = ('math', 'physics', 'chem')

def _convert(s, chem):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in SUB or c in SUP:
            tbl = SUB if c in SUB else SUP
            j = i
            while j < len(s) and s[j] in tbl: j += 1
            body = ''.join(tbl[ch] for ch in s[i:j])
            out.append(('_{%s}' if tbl is SUB else '^{%s}') % body); i = j
        elif c == '√':
            m = re.match(r'√\(([^)]*)\)|√([A-Za-z0-9.]+)', s[i:])
            if m:
                out.append(r'\sqrt{%s}' % (m.group(1) or m.group(2))); i += m.end()
            else:
                out.append(r'\sqrt{}'); i += 1
        elif c in SYM:
            out.append(SYM[c] + (' ' if SYM[c].startswith('\\') and not SYM[c].endswith(' ') else '')); i += 1
        else:
            out.append(c); i += 1
    t = ''.join(out)
    if chem:   # keep upright letters for formulas like H_{2}SO_{4}
        t = re.sub(r'(?<![\\A-Za-z])([A-Z][A-Za-z0-9_{}^+\-()]*)', lambda m: r'\mathrm{%s}' % m.group(1)
                   if re.search(r'[A-Z][a-z]?(_\{|\d|\^)|^[A-Z][a-z]?$|^[A-Z][a-z]?[A-Z]', m.group(1)) else m.group(1), t)
    t = t.replace('->', r'\rightarrow ')
    return t.strip()

def _is_chem(tok):
    return bool(re.search(r'[A-Z][a-z]?[₀-₉]|[A-Z][a-z]?\d?[⁰-⁹⁺⁻]|\b[A-Z][a-z]?[A-Z][a-z]?\d*\b', tok))

def wrap_unicode_math(text, subject=''):
    """Return text with maths spans wrapped as $$...$$ (idempotent: skips text already containing $$)."""
    if '$$' in text or not any(k in subject.lower() for k in MATH_SUBJECTS):
        return text
    # Skip primary fill-in-the-blank arithmetic lines (e.g. "2 × 2 = _____") — keep clean Unicode
    if '__' in text:
        return text
    maths = 'math' in subject.lower()
    toks = [(m.start(), m.end(), m.group()) for m in re.finditer(r'\S+', text)]
    n = len(toks)
    def core(t): return t.strip('.,;:?!')
    def trig(t):
        t = core(t)
        if '__' in t: return False
        if any(ch in TRIG for ch in t): return True
        return maths and bool(re.search(r'\^|[A-Za-z0-9]_[A-Za-z0-9{]|\d[a-z]\b|^[a-z]\d$|^=$', t))
    def operand(t):
        t = core(t)
        if '__' in t: return False
        return bool(re.fullmatch(r'[\d.,]+|[A-Za-z]|[A-Z][a-z]?\d*[+-]?|\(?[\d.,a-z+\-]+\)?', t)) and t not in ('a', 'I', 'A') or trig(t)
    mark = [False] * n
    for i, (_, _, t) in enumerate(toks):
        if trig(t): mark[i] = True
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if not mark[i]: continue
            if core(toks[i][2]) in OPS:      # an operator that is itself marked pulls in both operands
                for d in (-1, 1):
                    j = i + d
                    if 0 <= j < n and not mark[j] and operand(toks[j][2]):
                        mark[j] = True; changed = True
            for d in (-1, 1):
                j = i + d
                if 0 <= j < n and not mark[j] and core(toks[j][2]) in OPS:
                    k = j + d
                    if 0 <= k < n and (operand(toks[k][2])):
                        mark[j] = mark[k] = True; changed = True
    out, i, last = [], 0, 0
    while i < n:
        if mark[i]:
            j = i
            while j + 1 < n and mark[j + 1]: j += 1
            a, b = toks[i][0], toks[j][1]
            span = text[a:b]
            tail = re.search(r'[.,;:?!]+$', span)
            if tail: b -= len(tail.group()); span = text[a:b]
            out.append(text[last:a]); out.append('$$' + _convert(span, _is_chem(span) and not maths) + '$$'); last = b
            i = j + 1
        else:
            i += 1
    out.append(text[last:])
    return ''.join(out)


CODE_SUBJECTS = ('computer', 'it (', 'information tech')
_CODE = [r'\bfor\s+\w+\s+in\s+[\w.]+\([^)]*\)\s*:?', r'\b(?:print|input|len|range|int|float|str|list|tuple|dict|set|sorted|sum|max|min|type|open)\([^()]*(?:\([^()]*\)[^()]*)*\)',
         r'\b\w+\.(?:append|extend|insert|pop|remove|sort|reverse|index|count|keys|values|items|read|write|split|join|upper|lower)\([^()]*\)',
         r'\b[a-z_]\w*\s*=\s*(?:\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|"[^"]*"|\'[^\']*\')', r'\b(?:while|if|elif)\s+[^:?]{1,40}:']

def mark_inline_code(text, subject=''):
    """wrap Python-looking snippets in `backticks` (rendered monospace). Idempotent."""
    if '`' in text or not any(k in subject.lower() for k in CODE_SUBJECTS): return text
    spans = []
    for pat in _CODE:
        for m in re.finditer(pat, text): spans.append((m.start(), m.end()))
    spans.sort(); merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]: merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else: merged.append((a, b))
    out, last = [], 0
    for a, b in merged:
        out.append(text[last:a]); out.append('`' + text[a:b].rstrip() + '`'); last = b
    out.append(text[last:]); return ''.join(out)
