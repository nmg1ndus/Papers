"""paper(dict) -> school-format .docx, built on the school template (header untouched)."""
import os, re, shutil, subprocess, tempfile, zipfile
from . import config as C
from . import latex_img as L

TAB = 'w:pos="10440"'
TEMPLATE = os.path.join(os.path.dirname(__file__), '..', 'templates', 'school_template.docx')
TABR = '<w:r><w:tab /></w:r>'
WP = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'


def _est_bold_twips(text, pt=12.0):
    """Estimate bold proportional serif text width in twips (1pt = 20 twips) with zero external font dependencies."""
    units = 0.0
    for ch in text:
        if ch in ' ilIjtfr.,:;!|()[]': units += 0.34
        elif ch in 'MWm@': units += 0.88
        elif ch.isupper() or ch in 'w': units += 0.68
        elif ch.isdigit(): units += 0.52
        else: units += 0.50
    return units * pt * 20.0

def _build_header_para(lab, subject, mm, tm, inner_w=10100):
    """Build the header box <w:p> with mathematically equal spacing between Class, Subject, MM, and Time."""
    t1 = f'Class: {lab}'
    t2 = f'Subject: {subject}'
    t3 = f'MM: {mm}'
    t4 = f'Time: {tm}'
    pt = 12.0
    for cand_pt in (12.0, 11.0, 10.5):
        w1, w2, w3, w4 = (_est_bold_twips(t, cand_pt) for t in (t1, t2, t3, t4))
        if w1 + w2 + w3 + w4 + 450 <= inner_w or cand_pt == 10.5:
            pt = cand_pt
            break
    gap = max((inner_w - (w1 + w2 + w3 + w4)) / 3.0, 100.0)
    pos1 = int(round(w1 + gap))
    pos2 = int(round(w1 + gap + w2 + gap))
    pos3 = int(inner_w)
    sz = int(round(pt * 2))
    rpr = f'<w:rPr><w:rFonts w:asciiTheme="majorBidi" w:hAnsiTheme="majorBidi" w:cstheme="majorBidi" /><w:b /><w:sz w:val="{sz}" /><w:szCs w:val="{sz}" /></w:rPr>'
    tabs = f'<w:tabs><w:tab w:val="left" w:pos="{pos1}" /><w:tab w:val="left" w:pos="{pos2}" /><w:tab w:val="right" w:pos="{pos3}" /></w:tabs>'
    return (
        f'<w:p><w:pPr>{tabs}{rpr}</w:pPr>'
        f'<w:r>{rpr}<w:t xml:space="preserve">{esc(t1)}</w:t></w:r>'
        f'<w:r>{rpr}<w:tab /><w:t xml:space="preserve">{esc(t2)}</w:t></w:r>'
        f'<w:r>{rpr}<w:tab /><w:t xml:space="preserve">{esc(t3)}</w:t></w:r>'
        f'<w:r>{rpr}<w:tab /><w:t xml:space="preserve">{esc(t4)}</w:t></w:r>'
        '</w:p>'
    )

def esc(s): return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

class Doc:
    def __init__(self, math_mode='images', engine='auto', pt=11.0, ans_line=360, hindi=False, bold_titles=True):
        self.ans_line = ans_line; self.k = 11.0 / pt
        self.media = {}                    # name -> png bytes
        self.rels = []                     # (rid, target)
        self.n = 0; self.math_mode = math_mode; self.engine = engine; self.pt = pt
        self.hindi = hindi; self.bold_titles = bold_titles
        self.errors = []

    # ---- inline runs -------------------------------------------------------------------------------------
    MONO = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Courier New" w:eastAsia="Courier New" /><w:sz w:val="20" /><w:szCs w:val="20" />'

    def _run(self, t, b=False, i=False, mono=False):
        rp = ''
        sz = '' if mono or self.pt == 11 else f'<w:sz w:val="{int(self.pt * 2)}" /><w:szCs w:val="{int(self.pt * 2)}" />'
        if b or i or mono or sz:
            rp = '<w:rPr>' + (self.MONO.replace('w:val="20"', f'w:val="{int(self.pt * 2) - 2}"') if mono else '') + ('<w:b /><w:bCs />' if b else '') + ('<w:i /><w:iCs />' if i else '') + sz + '</w:rPr>'
        return f'<w:r>{rp}<w:t xml:space="preserve">{esc(t)}</w:t></w:r>'

    def _img(self, tex, bold=False):
        try:
            png, w, h, depth = L.render(tex, self.pt, self.engine)
        except Exception as e:
            self.errors.append(f'LaTeX failed for ${tex}$: {e}')
            return self._run(tex, bold)
        self.n += 1; name = f'math{self.n}.png'; rid = f'rIdMath{self.n}'
        self.media[name] = png; self.rels.append((rid, 'media/' + name))
        cx, cy = int(w * 3048), int(h * 3048)        # 914400 EMU / 300 dpi
        pos = -int(round(depth * 0.48))              # half-points below the baseline
        return (f'<w:r><w:rPr><w:position w:val="{pos}" /></w:rPr><w:drawing><wp:inline xmlns:wp="{WP}" distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}" /><wp:docPr id="{1000 + self.n}" name="eq{self.n}" descr="{esc(tex)}" />'
                '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{self.n}" name="{name}" /><pic:cNvPicPr /></pic:nvPicPr>'
                f'<pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="{rid}" /><a:stretch><a:fillRect /></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0" /><a:ext cx="{cx}" cy="{cy}" /></a:xfrm><a:prstGeom prst="rect"><a:avLst /></a:prstGeom></pic:spPr></pic:pic>'
                '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def R(self, text, b=False, i=False):
        if '$$' not in text and '`' not in text: return self._run(text, b, i)
        out = []
        for k, part in enumerate(re.split(r'\$\$(.+?)\$\$', text, flags=re.S)):
            if k % 2 == 0:
                for j, seg in enumerate(re.split(r'`([^`]+)`', part)):       # `inline code` -> monospace
                    if seg: out.append(self._run(seg, b, i, mono=(j % 2 == 1)))
            else:
                out.append(self._img(part, b) if self.math_mode == 'images' else self._run('$$' + part + '$$', b, i))
        return ''.join(out)

    def code(self, lines):
        """program listing: monospace, indentation kept, never split across pages"""
        o = ''
        for k, l in enumerate(lines):
            ind = len(l) - len(l.lstrip(' '))
            kn = '<w:keepNext />' if k < len(lines) - 1 else ''
            o += (f'<w:p><w:pPr>{kn}<w:keepLines /><w:spacing w:before="0" w:after="{80 if k == len(lines) - 1 else 0}" /><w:ind w:left="{720 + 90 * ind}" /></w:pPr>'
                  f'{self._run(l.strip(), mono=True)}</w:p>')
        return o

    # ---- paragraphs --------------------------------------------------------------------------------------
    def instr(self, label, text):
        return f'<w:p><w:pPr><w:spacing w:before="120" w:after="140" /></w:pPr>{self.R(label, True, True)}{self.R(": ", True)}{self.R(text)}</w:p>'

    def section(self, name):
        return f'<w:p><w:pPr><w:keepNext /><w:spacing w:before="180" w:after="80" /><w:jc w:val="center" /></w:pPr><w:r><w:rPr><w:b /><w:bCs /><w:sz w:val="{int(self.pt * 2) + 2}" /><w:szCs w:val="{int(self.pt * 2) + 2}" /></w:rPr><w:t>{esc(name)}</w:t></w:r></w:p>'

    def title(self, t, m):
        # Kindergarten uses regular weight Q-title + bold right-aligned marks; Junior/Senior use bold title + bold marks
        return f'<w:p><w:pPr><w:keepNext /><w:keepLines /><w:tabs><w:tab w:val="right" {TAB} /></w:tabs><w:spacing w:before="160" w:after="80" /></w:pPr>{self.R(t, self.bold_titles)}{TABR}{self.R(m or "", True)}</w:p>'

    def wordbank(self, text):
        return f'<w:p><w:pPr><w:keepNext /><w:keepLines /><w:spacing w:before="40" w:after="100" /><w:ind w:left="720" /></w:pPr>{self.R(text, True)}</w:p>'

    def q(self, text, m=None, after=100, ind=360, before=0):
        mm = f'{TABR}{self.R(f"[{m}]", True)}' if m not in (None, '') else ''
        bef = f'w:before="{before}" ' if before else ''
        return f'<w:p><w:pPr><w:keepLines /><w:tabs><w:tab w:val="right" {TAB} /></w:tabs><w:spacing {bef}w:after="{after}" /><w:ind w:left="{ind}" w:hanging="360" /></w:pPr>{self.R(text)}{mm}</w:p>'

    def sub(self, text, m=None, after=80, ind=720, hang=360):
        mm = f'{TABR}{self.R(f"[{m}]", True)}' if m not in (None, '') else ''
        tabs = f'<w:tabs><w:tab w:val="right" {TAB} /></w:tabs>' if mm else ''
        return f'<w:p><w:pPr><w:keepLines />{tabs}<w:spacing w:after="{after}" /><w:ind w:left="{ind}" w:hanging="{hang}" /></w:pPr>{self.R(text)}{mm}</w:p>'

    def grid(self, items, ind=720, after=80):
        """Render short items cleanly in 2 columns."""
        o = ''
        for idx in range(0, len(items), 2):
            left = items[idx]
            right = items[idx + 1] if idx + 1 < len(items) else None
            parts = self.R(left) + (TABR + self.R(right) if right else '')
            o += f'<w:p><w:pPr><w:keepLines /><w:tabs><w:tab w:val="left" w:pos="5400" /></w:tabs><w:spacing w:after="{after}" /><w:ind w:left="{ind}" /></w:pPr>{parts}</w:p>'
        return o

    def center_b(self, text): return f'<w:p><w:pPr><w:spacing w:before="40" w:after="60" /><w:jc w:val="center" /></w:pPr>{self.R(text, True)}</w:p>'
    def note(self, text): return f'<w:p><w:pPr><w:keepNext /><w:spacing w:after="80" /><w:ind w:left="360" /></w:pPr>{self.R(text, False, True)}</w:p>'
    def passage(self, text): return f'<w:p><w:pPr><w:keepNext /><w:spacing w:after="100" /><w:ind w:left="360" /><w:jc w:val="both" /></w:pPr>{self.R(text)}</w:p>'
    def poem(self, lines):
        return ''.join(f'<w:p><w:pPr><w:keepNext /><w:keepLines /><w:spacing w:after="20" /><w:ind w:left="1080" /></w:pPr>{self.R(l, False, True)}</w:p>' for l in lines) + '<w:p><w:pPr><w:spacing w:after="80" /></w:pPr></w:p>'
    def vmath(self, pairs):
        """Render vertical arithmetic sums side-by-side (e.g. 63 - 25 and 81 - 76)."""
        tabs = '<w:tabs><w:tab w:val="left" w:pos="1500"/><w:tab w:val="right" w:pos="2400"/><w:tab w:val="left" w:pos="5000"/><w:tab w:val="left" w:pos="5800"/><w:tab w:val="right" w:pos="6700"/></w:tabs>'
        r1 = ''.join((TABR if k else '') + self.R(f'{k+1}.') + TABR + TABR + self.R(a) for k, (a, op, b) in enumerate(pairs[:2]))
        r2 = ''.join((TABR if k else '') + TABR + self.R(op) + TABR + self.R(b) for k, (a, op, b) in enumerate(pairs[:2]))
        r3 = ''.join((TABR if k else '') + TABR + self.R('————') + (TABR if k == 0 else '') for k in range(min(2, len(pairs))))
        o = (f'<w:p><w:pPr><w:keepNext /><w:keepLines />{tabs}<w:spacing w:before="120" w:after="0" /><w:ind w:left="720" /></w:pPr>{r1}</w:p>'
             f'<w:p><w:pPr><w:keepNext /><w:keepLines />{tabs}<w:spacing w:before="40" w:after="0" /><w:ind w:left="720" /></w:pPr>{r2}</w:p>'
             f'<w:p><w:pPr><w:keepLines />{tabs}<w:spacing w:before="0" w:after="240" /><w:ind w:left="720" /></w:pPr>{r3}</w:p>')
        return o

    def blank(self, twips): return f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="{twips}" w:lineRule="exact" /></w:pPr></w:p>'

    def match(self, left, right):
        rows = f'<w:p><w:pPr><w:keepNext /><w:tabs><w:tab w:val="left" w:pos="4800" /></w:tabs><w:spacing w:after="60" /><w:ind w:left="720" /></w:pPr>{self.R("Column A", True)}{TABR}{self.R("Column B", True)}</w:p>'
        for i in range(max(len(left), len(right))):
            a = f'{i+1}. {left[i]}' if i < len(left) else ''
            b = f'({"abcdefgh"[i]}) {right[i]}' if i < len(right) else ''
            rows += f'<w:p><w:pPr><w:keepLines /><w:tabs><w:tab w:val="left" w:pos="4800" /></w:tabs><w:spacing w:after="50" /><w:ind w:left="720" /></w:pPr>{self.R(a)}{TABR}{self.R(b)}</w:p>'
        return rows

    def ans(self, n, label='Ans.', ind=720):
        """n ruled answer lines (underscore-leader tab, right aligned at the margin)."""
        o = ''
        for k in range(n):
            lab = self.R(label + ' ') if k == 0 else ''
            keep = '<w:keepNext />' if k < n - 1 else ''
            after = '100' if k == n - 1 else '0'
            o += (f'<w:p><w:pPr>{keep}<w:tabs><w:tab w:val="right" w:pos="10440" w:leader="underscore" /></w:tabs>'
                  f'<w:spacing w:before="0" w:after="{after}" w:line="{self.ans_line}" w:lineRule="exact" /><w:ind w:left="{ind}" /></w:pPr>{lab}{TABR}</w:p>')
        return o

    def mcq(self, label, qtext, opts, ind=360):
        a = f'<w:p><w:pPr><w:keepNext /><w:keepLines /><w:spacing w:after="40" /><w:ind w:left="{ind}" w:hanging="360" /></w:pPr>{self.R(f"{label} {qtext}".strip())}</w:p>'
        plain = lambda o: re.sub(r'\$\$(.+?)\$\$', lambda m: 'x' * max(6, int(len(re.sub(r'\\[a-z]+|[{}]', '', m.group(1))) * 1.1)), o).replace('`', '')
        Lmax = max(len(plain(o)) for o in opts)
        ab = 'कखगघ' if self.hindi else 'abcd'
        opt_ind = ind
        if Lmax <= 15 * self.k and len(opts) <= 4:
            tabs = ''.join(f'<w:tab w:val="left" w:pos="{p}" />' for p in (opt_ind + 2400, opt_ind + 4800, opt_ind + 7200))
            parts = ''.join((TABR if i else '') + self.R(f'({ab[i]}) {o}') for i, o in enumerate(opts))
            b = f'<w:p><w:pPr><w:keepLines /><w:tabs>{tabs}</w:tabs><w:spacing w:after="100" /><w:ind w:left="{opt_ind}" /></w:pPr>{parts}</w:p>'
        elif Lmax <= 34 * self.k and len(opts) <= 4:
            b = ''
            for r, (x, y) in enumerate([(0, 1), (2, 3)]):
                if x >= len(opts): break
                parts = self.R(f'({ab[x]}) {opts[x]}') + (TABR + self.R(f'({ab[y]}) {opts[y]}') if y < len(opts) else '')
                b += (f'<w:p><w:pPr>{"<w:keepNext />" if r == 0 and len(opts) > 2 else ""}<w:keepLines /><w:tabs><w:tab w:val="left" w:pos="5400" /></w:tabs>'
                      f'<w:spacing w:after="{100 if r == 1 or len(opts) <= 2 else 30}" /><w:ind w:left="{opt_ind}" /></w:pPr>{parts}</w:p>')
        else:
            b = ''.join(f'<w:p><w:pPr>{"<w:keepNext />" if k < len(opts) - 1 else ""}<w:spacing w:after="{100 if k == len(opts) - 1 else 25}" /><w:ind w:left="{opt_ind}" /></w:pPr>{self.R(f"({ab[k] if k < len(ab) else chr(97 + k)}) {o}")}</w:p>' for k, o in enumerate(opts))
        return a + b

COMPACT = [('w:before="180" w:after="80"', 'w:before="80" w:after="20"'), ('w:before="160" w:after="80"', 'w:before="60" w:after="30"'),
           ('w:after="140"', 'w:after="40"'), ('w:after="100"', 'w:after="35"'), ('w:after="80"', 'w:after="25"'),
           ('w:after="60"', 'w:after="20"'), ('w:after="40"', 'w:after="15"')]

def short_answer(text):
    return bool(re.match(r'\s*(name|write the full form|give one|who|which|what is the (name|full form|unit|symbol)|state the|mention one|find a word|one word)\b', text, re.I)) and len(text) < 90

def lines_for(item, group_mark=None):
    if item.get('lines') is not None: return int(item['lines'])
    m = item.get('marks') if item.get('marks') not in (None, '') else group_mark
    try: m = float(m)
    except Exception: m = None
    if m is None:
        return 2 if (item.get('short') or short_answer(item.get('text', ''))) else 3
    return 2 if m <= 1 else 3 if m <= 2 else 5 if m <= 3 else 6

def body_xml(doc, paper, answer_space, senior, extra=0):
    meta = paper['meta']; hindi = 'hindi' in meta['subject'].lower()
    label = 'उत्तर.' if hindi else 'Ans.'
    q_ind = 360 if senior else 720
    is_math = 'math' in meta['subject'].lower()
    if is_math:
        answer_space = False
    x = ''; group_noans = False; group_tf = False; group_each_mark = None; tf_tab_pos = 7600
    blocks = paper['blocks']
    idx = 0
    while idx < len(blocks):
        b = blocks[idx]
        t = b.get('t')
        if t == 'title':
            ttl_txt = b.get('text', '')
            group_tf = bool(re.search(r"true\s*(?:or|and|/)\s*false|'T'.*'F'|\btrue\b.*\bfalse\b|सत्य.*असत्य|सही.*गलत", ttl_txt, re.I))
            group_noans = group_tf or bool(re.search(r'tick|fill|match|multiple|mcq|choose|select|circle|rearrange|underline|change|pattern|table|subtract|next two|repeated addition|map work|सही|छाँटकर|शुद्ध|विलोम|अर्थ', ttl_txt, re.I))
            # Infer per-question marks from title marks like "(3 × 2 = 6)" or "(1 × 3 = 3)"
            gm_m = re.search(r'(\d+)\s*[×x*]\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)', b.get('marks', ''))
            group_each_mark = float(gm_m.group(2)) if gm_m else None
            if group_tf:
                # Place aligned [     ] brackets cleanly right after the longest T/F statement (not all the way at 10440)
                max_w = 0
                j = idx + 1
                while j < len(blocks) and blocks[j].get('t') not in ('title', 'section'):
                    if blocks[j].get('t') == 'q':
                        clean_s = re.sub(r'[\s._—–-]+$', '', blocks[j]['text']).rstrip('.') + '.'
                        w = _est_bold_twips((blocks[j].get('no', '') + ' ' + clean_s).strip(), doc.pt * 0.92)
                        if w > max_w: max_w = w
                    j += 1
                tf_tab_pos = int(min(max(q_ind + max_w + 1600, 8200), 9200))
            x += doc.title(C.colon_title(ttl_txt) if senior else ttl_txt, b.get('marks', ''))
            idx += 1
            continue
        if t == 'section':
            x += doc.section(b['text']); idx += 1; continue
        if t == 'wordbank':
            x += doc.wordbank(b['text']); idx += 1; continue
        if t == 'mcq':
            x += doc.mcq(b.get('no', ''), b['text'], b['options'], ind=q_ind); idx += 1; continue
        if t in ('q', 'sub'):
            # Check if a consecutive run of >=4 short no-space items can render cleanly in 2 columns (like I_Maths Q3 or XI_Hindi Q3)
            run_end = idx
            while run_end < len(blocks) and blocks[run_end].get('t') == t and not blocks[run_end].get('marks'):
                txt_full = ((blocks[run_end].get('no', '') + ' ' + blocks[run_end]['text']).strip() if t == 'q' else blocks[run_end]['text'])
                if len(txt_full) <= 28 and (not answer_space or group_noans or blocks[run_end].get('no_space')):
                    run_end += 1
                else:
                    break
            if run_end - idx >= 4 and (group_noans or not answer_space):
                items = [((blocks[k].get('no', '') + ' ' + blocks[k]['text']).strip() if t == 'q' else blocks[k]['text']) for k in range(idx, run_end)]
                x += doc.grid(items, ind=q_ind)
                idx = run_end
                continue

            m = b.get('marks') if (senior or b.get('show_marks')) else None
            needs_ans = answer_space and b.get('answer', True) and not b.get('no_space') and not (group_noans and 'lines' not in b)
            prev_t = blocks[idx - 1].get('t') if idx > 0 else None
            q_bef = 140 if prev_t == 'sub' else 0
            if group_tf and t == 'q':
                tf_txt = re.sub(r'[\s._—–-]+$', '', b['text']).rstrip('.') + '.'
                q_full = (b.get('no', '') + ' ' + tf_txt).strip() if b.get('no') else tf_txt
                x += f'<w:p><w:pPr><w:keepLines /><w:tabs><w:tab w:val="left" w:pos="{tf_tab_pos}" /></w:tabs><w:spacing w:after="90" /><w:ind w:left="{q_ind}" w:hanging="360" /></w:pPr>{doc.R(q_full)}{TABR}{doc.R("[       ]")}</w:p>'
            else:
                x += (doc.q((b.get('no', '') + ' ' + b['text']).strip() if b.get('no') else b['text'], m, after=40 if needs_ans else 90, ind=q_ind, before=q_bef) if t == 'q'
                      else doc.sub(b['text'], m, after=40 if needs_ans else 70))
            if needs_ans:
                x += doc.ans(lines_for(b, group_each_mark) + (extra if b.get('lines') is None else 0), label, ind=q_ind)
            idx += 1
            continue
        elif t == 'code': x += doc.code(b['lines'])
        elif t == 'passage': x += doc.passage(b['text'])
        elif t == 'poem': x += doc.poem(b['lines'])
        elif t == 'or': x += doc.center_b('OR' if not hindi else 'अथवा')
        elif t == 'note': x += doc.note(b['text'])
        elif t == 'match': x += doc.match(b['left'], b['right'])
        elif t == 'vmath': x += doc.vmath(b['pairs'])
        elif t == 'blank_space': x += doc.blank(int(b.get('twips', 600)))
        else: raise ValueError(f'unknown block type {t!r}')
        idx += 1
    return x

def build_docx(paper, out, answer_space=None, compact=False, math_mode='images', engine='auto',
               subj_gap=None, tgap=0, nofooter=None, template=None, profile=None):
    meta = paper['meta']
    cls, sec = C.norm_class(meta['class'])
    pname, prof = C.profile_for(cls, profile)
    senior = prof['colon_titles']
    if answer_space is None: answer_space = C.default_answer_space(cls, pname)
    if nofooter is None: nofooter = not prof['page_number']
    if template is None: template = os.path.join(os.path.dirname(__file__), '..', 'templates', prof['template'])
    doc_extra = prof['extra_lines']
    subject = C.subject_with_code(cls, meta['subject'])
    mm = str(meta['mm']); tm = meta.get('time') or C.default_time(cls, mm)
    hindi = 'hindi' in subject.lower()
    doc = Doc(math_mode, engine, prof['font_pt'], prof['ans_line'], hindi=hindi, bold_titles=prof.get('bold_titles', True))
    doc.pt = prof['font_pt']
    ins = doc.instr('सामान्य निर्देश' if hindi else 'General Instructions', paper.get('instructions') or C.default_instruction(cls, subject))
    body = body_xml(doc, paper, answer_space, senior, doc_extra)
    sc = prof['space']
    if sc != 1.0:
        scale = lambda m: f'w:{m.group(1)}="{int(int(m.group(2)) * sc)}"'
        body = re.sub(r'w:(after|before)="(\d+)"', scale, body); ins = re.sub(r'w:(after|before)="(\d+)"', scale, ins)
    if compact:
        for a, b in COMPACT: body = body.replace(a, b); ins = ins.replace(a, b)
    w = tempfile.mkdtemp()
    with zipfile.ZipFile(template or TEMPLATE) as z: z.extractall(w)
    p = w + '/word/document.xml'; d = open(p, encoding='utf8').read()
    lab = C.class_label(cls, sec)
    gap_given = subj_gap is not None
    gap = C.subject_gap(subject) if subj_gap is None else subj_gap
    if prof['header'] == 'box':
        hdr_p = _build_header_para(lab, subject, mm, tm, inner_w=10100)
        d, k = re.subn(r'<w:p [^>]*>(?:(?!</w:p>).)*?Class: VI(?:(?!</w:p>).)*?Time: 40 Minutes(?:(?!</w:p>).)*?</w:p>', lambda _: hdr_p, d, flags=re.S)
        assert k == 2, f'template header not recognised (matched {k})'
        if meta.get('exam'):
            exam_rpr = (
                '<w:rPr><w:rFonts w:asciiTheme="majorBidi" w:hAnsiTheme="majorBidi" w:cstheme="majorBidi" />'
                '<w:bCs /><w:noProof /><w:color w:val="000000" w:themeColor="text1" />'
                '<w:sz w:val="28" /><w:szCs w:val="28" />'
                '<w14:shadow w14:blurRad="12700" w14:dist="38100" w14:dir="2700000" w14:sx="100000" w14:sy="100000" w14:kx="0" w14:ky="0" w14:algn="tl">'
                '<w14:schemeClr w14:val="bg1"><w14:lumMod w14:val="50000" /></w14:schemeClr></w14:shadow>'
                '<w14:textOutline w14:w="9525" w14:cap="flat" w14:cmpd="sng" w14:algn="ctr">'
                '<w14:noFill /><w14:prstDash w14:val="solid" /><w14:round /></w14:textOutline></w:rPr>'
            )
            exam_p = f'<w:p><w:pPr><w:jc w:val="center" />{exam_rpr}</w:pPr><w:r>{exam_rpr}<w:t>{esc(meta["exam"])}</w:t></w:r></w:p>'
            d, ek = re.subn(r'<w:p [^>]*>(?:(?!</w:p>).)*?Periodic Test(?:(?!</w:p>).)*?2026-27(?:(?!</w:p>).)*?</w:p>', lambda _: exam_p, d, flags=re.S)
            assert ek == 2, f'exam header not recognised (matched {ek})'
    else:
        assert len(re.findall(r'Class: I +<', d)) == 2 and d.count('Subject: English') == 2, 'kindergarten template header not recognised'
        d = re.sub(r'Class: I( +)<', lambda m: 'Class: ' + lab + ' ' * max(16 - len(lab), 1) + '<', d)
        d = d.replace('Subject: English', 'Subject: ' + esc(subject))
        delta = max(len(subject) - len('English'), 0)
        d, k = re.subn(r'( +)MM: 20( +)Time: 40 Minutes',
                       lambda m: ' ' * max(len(m.group(1)) - delta + (gap if gap_given else 0), 2) + 'MM: ' + mm + ' ' * max(len(m.group(2)) + tgap, 2) + 'Time: ' + tm, d); assert k == 2
    i = d.index('General Instructions'); ps = d.rfind('<w:p ', 0, i); e = d.index('<w:sectPr ')
    d = d[:ps] + ins + body + d[e:]
    if nofooter: d = re.sub(r'<w:footerReference[^>]*/>', '', d)
    open(p, 'w', encoding='utf8').write(d)
    if doc.rels:
        os.makedirs(w + '/word/media', exist_ok=True)
        for name, png in doc.media.items(): open(w + '/word/media/' + name, 'wb').write(png)
        rp = w + '/word/_rels/document.xml.rels'; r = open(rp, encoding='utf8').read()
        add = ''.join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="{t}"/>' for rid, t in doc.rels)
        open(rp, 'w', encoding='utf8').write(r.replace('</Relationships>', add + '</Relationships>'))
        cp = w + '/[Content_Types].xml'; c = open(cp, encoding='utf8').read()
        if 'Extension="png"' not in c:
            open(cp, 'w', encoding='utf8').write(c.replace('<Default ', '<Default Extension="png" ContentType="image/png"/><Default ', 1))
    if os.path.exists(out): os.remove(out)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(w + '/[Content_Types].xml', '[Content_Types].xml')
        for root, _, files in os.walk(w):
            for f in files:
                full = os.path.join(root, f); rel = os.path.relpath(full, w)
                if rel != '[Content_Types].xml': z.write(full, rel)
    shutil.rmtree(w, ignore_errors=True)
    return doc.errors
