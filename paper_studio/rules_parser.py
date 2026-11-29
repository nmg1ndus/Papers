"""Offline (no-AI) parser: raw text -> paper dict. Handles English, Hindi, Maths, Science & Primary teacher papers."""
import re
from . import config as C
from .mathconv import wrap_unicode_math

NOISE = re.compile(
    r'(practice paper|periodic\s*\.?\s*test\s*[–\-]?\s*(?:\d|I{1,3})|p\.?\s*t\.?\s*[–\-]?\s*(?:iii|ii|i|lll|3|2|1)\b'
    r'|chapter\s*:|page\s*\d+\s*(of|/)\s*\d+|^\s*-?\s*\d+\s*-?\s*$|end of (the )?question paper|\*{3}|www\.|all the best|best of luck'
    r'|^\s*\|[-\s|]+\|\s*$|^\s*note\s*:\s*attempt\s+all|^\s*202\d\s*[-–]\s*\d{2}\s*$|^\s*hours?\s*$|^\s*minutes?\s*$)',
    re.I,
)
HEADER = re.compile(
    r'^(vihan|pakari|periodic|class[\s.\-–:]|sub(?:ject)?[\s.\-–:]|name[\s.:_—–-]|roll\s*no|sec(?:tion)?\s*[:._—–-]+\s*(?:_|\broll\b|$)|reg\.?\s*no'
    r'|m\.?\s*m\.?[\s.:_\-–]|max(?:imum)?\s*marks|time[\s.:_\-–]|date[\s.:_\-–]|set[\s.:_\-–]|school|economics question paper)',
    re.I,
)
SECTION = re.compile(
    r'^[“"\' ]*(section|part)\s*[-–: ]*\s*([A-E]|[IVX]+)\b(?!.*\b(has|have|contains?|consists?|carries|carry)\b).*',
    re.I,
)
QTITLE = re.compile(
    r'^(?:(?:q\.?\s*\d+\.?)+|question\s*\d+|प्रश्न\s*\d+|प्र\.\s*\d+|पश्न\s*\d+)\s*[.:)_–\-]?\s*(.*)',
    re.I,
)
GROUP_VERB = re.compile(
    r'^(choose|tick|fill|write|answer|match|circle|rearrange|underline|change|do the following|subtract|add|multiply|divide'
    r'|complete|very short|short answer|long answer|multiple choice|name\b|draw\b|state\b|give\b|solve\b|read\b|wirite\b'
    r'|निम्नलिखित|निम्न|सही|नीचे दिए|विलोम|रेखांकित|वाच्य|दिए गए|टिप्पणी)',
    re.I,
)
NUMQ = re.compile(r'^\(?(\d{1,2})[.)]\s*(.*)')
ALPHA_SUB = re.compile(r'^\(?([a-f])\)\s*(.*)', re.I)
ROMAN_SUB = re.compile(r'^\(?((?:viii|vii|vi|iv|v|iii|ii|i|lll|ll|l|lV|IV|III|II|I))\)\s*(.*)')
OPT_LEAD = re.compile(r'^\s*[○●•\-]?\s*\(?([a-dA-D]|[कखगघ])[.)]\s*\S')
MISSING_A_OPT = re.compile(r'^(.+?)\s{2,}(?:\(b\)\s*|b\.\s+)(.+)', re.I)
MARKS_TAIL = re.compile(r'[\[(]\s*(\d+(?:\.\d+)?)\s*(?:marks?|अंक)?\s*[\])]\s*$|(?<!\d)(\d+(?:\.\d+)?)\s*(?:marks?|अंक)\.?\s*$', re.I)
GROUP_MARKS = re.compile(
    r'[–\-]?\s*[\[(]?\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)\s*(?:marks?|अंक)?\s*[\])]?',
    re.I,
)
BLANK_ANS_LINE = re.compile(r'^(?:ans\.?|उत्तर)\s*[-–:.]*\s*[_.…\s,]+$|^[_.…\s—–-]{5,}$', re.I)
WORDBANK_LINE = re.compile(r'^[\[(]\s*([^\]()]+,[^\]()]+)\s*[\])]\s*\.?$')
NOANS_TITLE = re.compile(
    r'tick|fill|true|false|match|multiple|mcq|choose|select|circle|rearrange|underline|change the first|case|pattern|table|subtract|next two|repeated addition'
    r'|सही|छाँटकर|शुद्ध|विलोम|अर्थ|शब्द',
    re.I,
)
TF_TITLE = re.compile(r'true\s*(?:or|and)\s*false|\'T\'.*\'F\'|\btrue\b.*\bfalse\b', re.I)
MATCH_TITLE = re.compile(r'\bmatch\b', re.I)

ROMAN_TO_INT = {'i': 1, 'l': 1, 'ii': 2, 'll': 2, 'iii': 3, 'lll': 3, 'iv': 4, 'lv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8}

def _norm_gm(m):
    a, b, c = m.group(1), m.group(2), m.group(3)
    return f'({a} × {b} = {c})'

def _clean_text(s):
    s = s.replace(r'\checkmark', '✓').replace('पश्न', 'प्रश्न')
    s = re.sub(r'^[○●•]\s+', '', s)
    s = re.sub(r'\s{2,}', ' ', s) if not re.search(r'\s{3,}(?:\(?[b-e]\)|[b-e]\.|[खगघ])', s) else s
    return s.strip()

def _clean(lines):
    out = []
    for l in lines:
        s = l.strip()
        if not s:
            out.append('')
            continue
        if NOISE.search(s):
            continue
        if BLANK_ANS_LINE.match(s):
            continue
        out.append(s)
    return out

def _split_options(line):
    line = re.sub(r'^[○●•]\s*', '', line.strip())
    # Case 1: missing (a) on first option, e.g. "Diwali    (b) Christmas" or "Leaf   (b) Root   (c) Fruit"
    if not OPT_LEAD.match(line):
        m = MISSING_A_OPT.match(line)
        if m:
            line = '(a) ' + line
    # Split on (a)/(b)/(c)/(d), a./b./c., or (क)/(ख)/(ग)/(घ)
    parts = re.split(
        r'\s{2,}(?=\(?[a-dA-D][.)]\s*|\(?[कखगघ][.)]\s*)|(?<=\S)\s+(?=\([a-dकखगघ]\)\s*|\b[b-d]\.\s+)',
        line.strip(),
    )
    opts = []
    for p in parts:
        m = re.match(r'\(?([a-dA-D]|[कखगघ])[.)]\s*(.*)', p.strip())
        if m:
            opts.append(m.group(2).strip().rstrip('.'))
        elif opts:
            opts[-1] += ' ' + p.strip()
    return [o for o in opts if o]

SETMARK = re.compile(r'^\s*(?:question paper\s*)?[-–(\[ ]*set\s*[-: ]*([A-D1-4])\b[^\n]*$', re.I | re.M)

def choose_hardest_set(text):
    """If the file holds several sets, return (text_of_hardest_set, name). Score = long/analytical wording."""
    ms = list(SETMARK.finditer(text))
    if len({m.group(1).upper() for m in ms}) < 2:
        return text, None
    parts = []
    for i, m in enumerate(ms):
        parts.append((m.group(1).upper(), text[m.start(): ms[i + 1].start() if i + 1 < len(ms) else len(text)]))
    def score(t):
        hard = len(re.findall(r'\b(explain|differentiate|describe|justify|derive|prove|evaluate|analy[sz]e|distinguish|calculate|why|compare|discuss|any (two|three|four))\b', t, re.I))
        return hard * 40 + len(t)
    parts = [x for x in parts if len(x[1]) > 300]
    best = max(parts, key=lambda x: score(x[1]))
    return best[1], best[0]

def _split_inline_options(t):
    """'Which key ...? (a) F2 (b) F4 (c) F5 (d) F7' -> (question, [options])"""
    m = re.search(r'\s\((?:a|क)\)\s', t)
    if not m:
        return t, []
    q, rest = t[:m.start()].strip(), t[m.start():]
    opts = re.split(r'\s*\(([a-dकखगघ])\)\s*', rest)
    opts = [o.strip() for o in opts[2::2] if o.strip()] if len(opts) > 2 else []
    return (q, opts) if len(opts) >= 2 else (t, [])

def _looks_like_mcq_opt_line(l):
    s = re.sub(r'^[○●•]\s*', '', l.strip())
    return bool(OPT_LEAD.match(s) or MISSING_A_OPT.match(s))

def _is_group_title(q_prefix, rest, raw_line, in_section):
    if GROUP_MARKS.search(raw_line):
        return True
    if GROUP_VERB.match(rest.strip()):
        return True
    if MARKS_TAIL.search(rest.strip()) and not rest.strip().endswith('?'):
        # e.g. "Q1. Fill in the blanks. (4 Marks)" or "प्र.1- ... ( 12 )"
        if len(rest.strip()) < 90:
            return True
    if not in_section and re.match(r'^(?:प्रश्न|प्र\.)', q_prefix):
        return True
    return False

def _norm_q_prefix(prefix, hindi=False):
    m = re.search(r'\d+', prefix)
    n = m.group(0) if m else '1'
    if hindi or re.match(r'^(?:प्रश्न|प्र\.|पश्न)', prefix):
        return f'प्रश्न {n}.'
    return f'Q{n}.'

def parse(text, meta):
    subject = meta.get('subject', '')
    hindi = 'hindi' in subject.lower()
    cls_num = 5
    try:
        cls_num = C.INV[C.norm_class(meta.get('class', '5'))[0]]
    except Exception:
        pass
    senior = cls_num >= 9

    text, chosen = choose_hardest_set(text)
    lines = _clean(text.splitlines())
    cut = len(lines)
    for i, l in enumerate(lines):
        if re.match(r'^(answer key|marking scheme|chapter coverage|answers?\s*:?$|solutions?\s*:?$)', l, re.I):
            cut = i
            break
    lines = lines[:cut]

    # Pre-pass: detect simple vertical arithmetic blocks like "6 3  2. 8 1" / "-2 5  -7 6"
    new_lines = []
    idx_l = 0
    while idx_l < len(lines):
        l1 = lines[idx_l]
        l2 = lines[idx_l + 1] if idx_l + 1 < len(lines) else ''
        if re.match(r'^(?:1\.?\s*)?\d(?:\s*\d){1,3}\s+(?:2\.?\s*)?\d(?:\s*\d){1,3}$', l1) and re.match(r'^[\-−+]\s*\d(?:\s*\d){1,3}\s+[\-−+]\s*\d(?:\s*\d){1,3}$', l2):
            top = [re.sub(r'\s+', '', part) for part in re.split(r'\s{2,}(?:\d\.\s*)?', re.sub(r'^\d\.\s*', '', l1.strip())) if re.search(r'\d', part)]
            bot = re.findall(r'([\-−+])\s*(\d(?:\s*\d){1,3})', l2)
            if len(top) >= 2 and len(bot) >= 2:
                pairs = '|'.join(f'{top[k]},{bot[k][0].replace("-", "−")},{bot[k][1].replace(" ", "")}' for k in range(min(len(top), len(bot))))
                new_lines.append('__VMATH__' + pairs)
                idx_l += 2
                continue
        new_lines.append(l1)
        idx_l += 1
    lines = new_lines

    blocks = []
    cur = None
    instr = []
    in_instr = False
    started = False
    noans = False
    in_section = False
    in_match = False
    match_left, match_right = [], []
    in_mcq_group = False
    in_tf_group = False
    q_counter = 0

    def flush_match():
        nonlocal in_match, match_left, match_right
        if match_left or match_right:
            blocks.append({'t': 'match', 'left': match_left, 'right': match_right})
        match_left, match_right = [], []
        in_match = False

    def flush():
        nonlocal cur
        if not cur:
            return
        q, opts = _split_inline_options(cur['text'])
        opts = cur['options'] or opts
        if len(opts) >= 2:
            cur.update(t='mcq', text=q if not cur['options'] else cur['text'], options=opts)
        else:
            t_clean = cur['text'].strip()
            if in_tf_group and '__' not in t_clean:
                t_clean = t_clean.rstrip('.') + '.   ___________'
            cur = {'t': 'q', 'no': cur['no'], 'text': t_clean, **({'marks': cur['marks']} if cur.get('marks') else {})}
            if noans:
                cur['no_space'] = True
        if cur['t'] == 'mcq':
            cur.pop('marks', None)
        blocks.append(cur)
        cur = None

    for l in lines:
        if not l:
            continue
        if re.match(r'^general instructions?\b|^सामान्य निर्देश\b', l, re.I):
            in_instr = True
            started = True
            rest = re.sub(r'^(?:general instructions?|सामान्य निर्देश)\s*[:\-–]?\s*', '', l, flags=re.I)
            if rest:
                instr.append(rest)
            continue
        if in_instr:
            if SECTION.match(l) or QTITLE.match(l):
                in_instr = False
            else:
                instr.append(re.sub(r'^\d+[.)]\s*', '', l))
                continue

        if not started:
            if SECTION.match(l) or QTITLE.match(l):
                started = True
            elif HEADER.match(l):
                continue
            elif NUMQ.match(l) and GROUP_VERB.match(NUMQ.match(l).group(2)):
                started = True
            elif not re.search(r'[?:]', l) and len(l) < 60:
                continue
            else:
                started = True

        # Skip stray header lines that appear mid-top (like Name___ / Roll No___ / Sec___)
        if HEADER.match(l) and len(blocks) == 0 and not cur:
            continue

        if l.startswith('__VMATH__'):
            flush()
            pairs = [tuple(p.split(',')) for p in l[9:].split('|')]
            blocks.append({'t': 'vmath', 'pairs': pairs})
            continue
        if re.fullmatch(r'(or|अथवा)', l, re.I):
            flush()
            flush_match()
            blocks.append({'t': 'or'})
            continue

        # Section header
        m = SECTION.match(l)
        if m and len(l) < 120:
            flush()
            flush_match()
            in_section = True
            in_mcq_group = False
            in_tf_group = False
            q_counter = 0
            l_clean = l.strip('“”"\' ')
            head = re.match(r'^(section|part)\s*[-–: ]*\s*([A-E]|[IVX]+)', l_clean, re.I)
            sec_txt = f"{head.group(1).upper()} {head.group(2).upper()}" if senior else f"{head.group(1).title()} – {head.group(2).upper()}"
            blocks.append({'t': 'section', 'text': sec_txt})
            rest = l_clean[head.end():]
            gm = GROUP_MARKS.search(rest)
            ttl = GROUP_MARKS.sub('', rest).strip(' -–:()') if gm else rest.strip(' -–:()')
            if ttl or gm:
                blocks.append({'t': 'title', 'text': ttl, 'marks': _norm_gm(gm) if gm else ''})
                noans = bool(NOANS_TITLE.search(ttl))
                in_mcq_group = bool(re.search(r'multiple|mcq|choose|select|tick', ttl, re.I))
                in_tf_group = bool(TF_TITLE.search(ttl))
                in_match = bool(MATCH_TITLE.search(ttl))
            continue

        # Title line immediately after a SECTION header (e.g. "Choose the correct ones: 20 × 1 = 20 Marks" or "Multiple Choice Questions ($$80 \times 1 = 80$$)")
        if blocks and blocks[-1]['t'] == 'section' and not cur and (GROUP_MARKS.search(l) or re.search(r'\$\$.*\\times.*\$\$', l) or GROUP_VERB.match(l)):
            l_nomath = re.sub(r'\$\$([^$]+)\$\$', lambda m: m.group(1).replace(r'\times', '×'), l)
            gm = GROUP_MARKS.search(l_nomath)
            ttl = GROUP_MARKS.sub('', l_nomath).strip(' -–:()') if gm else l_nomath.strip(' -–:()')
            noans = bool(NOANS_TITLE.search(ttl))
            in_mcq_group = bool(re.search(r'multiple|mcq|choose|select|tick', ttl, re.I))
            in_tf_group = bool(TF_TITLE.search(ttl))
            in_match = bool(MATCH_TITLE.search(ttl))
            blocks.append({'t': 'title', 'text': ttl, 'marks': _norm_gm(gm) if gm else ''})
            continue

        # Question-group title OR individual Q1. question
        m = QTITLE.match(l)
        if m:
            q_raw = l[:m.start(1)].strip()
            rest = _clean_text(m.group(1) or '')
            # Handle double prefix like "Q2.Q3. Rewrite..."
            rest = re.sub(r'^q\.?\s*\d+[.:)\-–]?\s*', '', rest, flags=re.I)
            if _is_group_title(q_raw, rest, l, in_section):
                flush()
                flush_match()
                q_counter = 0
                gm = GROUP_MARKS.search(rest)
                tm = None if gm else MARKS_TAIL.search(rest)
                t = rest
                if gm:
                    t = GROUP_MARKS.sub('', t).strip(' -–:')
                elif tm:
                    t = t[:tm.start()].strip(' -–:')
                noans = bool(NOANS_TITLE.search(t))
                in_mcq_group = bool(re.search(r'multiple|mcq|choose|select|tick', t, re.I)) and not bool(re.search(r'cross\s*\(x\)|wrong', t, re.I))
                in_tf_group = bool(TF_TITLE.search(t))
                in_match = bool(MATCH_TITLE.search(t))
                prefix = _norm_q_prefix(q_raw, hindi)
                marks_str = _norm_gm(gm) if gm else (f'({int(float(tm.group(1) or tm.group(2)))})' if tm else '')
                blocks.append({'t': 'title', 'text': f'{prefix} {t}', 'marks': marks_str})
                continue
            else:
                # Individual numbered question like "Q1. Which of the following is a fixed cost?"
                flush()
                flush_match()
                qnum = re.search(r'\d+', q_raw).group(0)
                mk = MARKS_TAIL.search(rest)
                marks = None
                if mk:
                    marks = mk.group(1) or mk.group(2)
                    rest = rest[:mk.start()].strip()
                cur = {'t': 'q', 'no': qnum + '.', 'text': rest, 'options': []}
                if marks:
                    cur['marks'] = marks
                continue

        # Numbered group title without "Q" (e.g. Class 2 Hindi: "1.निम्नलिखित शब्दो के अर्थ लिखो। (05)")
        nm = NUMQ.match(l)
        if nm and not cur and not in_match and GROUP_VERB.match(nm.group(2).strip()) and (GROUP_MARKS.search(l) or MARKS_TAIL.search(l)):
            flush()
            flush_match()
            q_counter = 0
            rest = _clean_text(nm.group(2))
            gm = GROUP_MARKS.search(rest)
            tm = None if gm else MARKS_TAIL.search(rest)
            t = GROUP_MARKS.sub('', rest).strip(' -–:') if gm else (rest[:tm.start()].strip(' -–:') if tm else rest)
            noans = bool(NOANS_TITLE.search(t))
            in_mcq_group = bool(re.search(r'multiple|mcq|choose|select|tick', t, re.I))
            in_tf_group = bool(TF_TITLE.search(t))
            in_match = bool(MATCH_TITLE.search(t))
            prefix = f'प्रश्न {nm.group(1)}.' if hindi else f'Q{nm.group(1)}.'
            marks_str = _norm_gm(gm) if gm else (f'({int(float(tm.group(1) or tm.group(2)))})' if tm else '')
            blocks.append({'t': 'title', 'text': f'{prefix} {t}', 'marks': marks_str})
            continue

        # Word bank right after a title
        if blocks and blocks[-1]['t'] == 'title' and WORDBANK_LINE.match(l):
            items = [x.strip() for x in WORDBANK_LINE.match(l).group(1).split(',') if x.strip()]
            blocks.append({'t': 'wordbank', 'text': '( ' + ',  '.join(items) + ' )'})
            continue

        # Inside Match the Following
        if in_match:
            if re.match(r'^(?:column\s*a|a\s+b|channel\s+program)', l, re.I):
                continue
            # Split left and right columns
            m_row = re.split(r'\s{2,}(?=\(?[a-f]\)[ .]|\b[a-f]\.\s*)|\t+', l.strip(), maxsplit=1)
            if len(m_row) == 2:
                L = re.sub(r'^(?:\d+[.)]|\([iIlvV]+\))\s*', '', m_row[0]).strip().rstrip('.')
                R = re.sub(r'^\(?[a-f][.)]\s*', '', m_row[1]).strip().rstrip('.')
                if L: match_left.append(L)
                if R: match_right.append(R)
                continue
            elif re.match(r'^\(?[a-f][.)]\s+', l.strip()):
                R = re.sub(r'^\(?[a-f][.)]\s*', '', l.strip()).strip().rstrip('.')
                match_right.append(R)
                continue
            elif match_right and len(l.strip()) < 30:
                match_right[-1] += ' ' + l.strip().rstrip('.')
                continue

        # Skip redundant sub-instruction like "Tick (✓) the correct option:" right under MCQ title
        if blocks and blocks[-1]['t'] == 'title' and re.match(r'^tick\s*\(?[✓✔\\a-z]*\)?\s*the\s*correct\s*option', l, re.I):
            continue

        # MCQ option lines for current question
        if cur and _looks_like_mcq_opt_line(l) and (in_mcq_group or not cur.get('no', '').startswith('(')):
            cur['options'] += _split_options(l)
            continue

        # Roman sub-items: (i), (ii), (I), (l), (ll), (lV), i)
        rm = ROMAN_SUB.match(l)
        if rm and (blocks or cur) and not (cur and cur['options'] and rm.group(1).lower() in ('a', 'b', 'c', 'd')):
            flush()
            key = rm.group(1).lower()
            idx = ROMAN_TO_INT.get(key)
            t = _clean_text(rm.group(2))
            mk = MARKS_TAIL.search(t)
            marks = None
            if mk:
                marks = mk.group(1) or mk.group(2)
                t = t[:mk.start()].strip()
            if senior:
                rlabel = f'({["i","ii","iii","iv","v","vi","vii","viii"][idx-1]})' if idx else f'({key})'
                blocks.append({'t': 'sub', 'text': f'{rlabel} {t}', **({'marks': marks} if marks else {}), **({'no_space': True} if noans else {})})
            else:
                q_counter = idx if idx else q_counter + 1
                cur = {'t': 'q', 'no': f'{q_counter}.', 'text': t, 'options': []}
                if marks: cur['marks'] = marks
            continue

        # Split inline numbered blank pairs like "1._______ 2._______"
        if re.match(r'^\d+[.)]\s*_+[\s,]+\d+[.)]\s*_+', l):
            flush()
            for pm in re.finditer(r'(\d+)[.)]\s*(_+)', l):
                blocks.append({'t': 'q', 'no': pm.group(1) + '.', 'text': '_______________', 'no_space': True})
            continue

        # Numbered question: 1. ...
        m = NUMQ.match(l)
        if m:
            flush()
            q_counter = int(m.group(1))
            t = _clean_text(m.group(2))
            mk = MARKS_TAIL.search(t)
            marks = None
            if mk:
                marks = mk.group(1) or mk.group(2)
                t = t[:mk.start()].strip()
            cur = {'t': 'q', 'no': f'{q_counter}.', 'text': t, 'options': []}
            if marks: cur['marks'] = marks
            continue

        # Alpha sub-items: a) 2, 4, 6... (when not MCQ options)
        am = ALPHA_SUB.match(l)
        if am and not in_mcq_group and not (cur and cur['options']):
            flush()
            t = _clean_text(am.group(2))
            mk = MARKS_TAIL.search(t)
            marks = None
            if mk:
                marks = mk.group(1) or mk.group(2)
                t = t[:mk.start()].strip()
            cur = {'t': 'q', 'no': f'({am.group(1).lower()})', 'text': t, 'options': []}
            if marks: cur['marks'] = marks
            continue

        # Unnumbered standalone question inside a group (e.g. Class 4 Science PDF, Class 1 EVS Q1 #1)
        if blocks and blocks[-1]['t'] in ('title', 'wordbank', 'mcq', 'q') and not cur:
            q_counter += 1
            t = _clean_text(l)
            cur = {'t': 'q', 'no': f'{q_counter}.', 'text': t, 'options': []}
            continue

        # If we already have a completed MCQ or Q and a new unnumbered question line arrives
        if cur and cur['options']:
            flush()
            q_counter += 1
            cur = {'t': 'q', 'no': f'{q_counter}.', 'text': _clean_text(l), 'options': []}
            continue

        # Unnumbered line in Fill-in-the-blanks / Short-answer where each line is a separate question
        if cur and not in_mcq_group and (
            '__' in cur['text'] or cur['text'].endswith('?') or cur['text'].endswith('.')
        ) and ('__' in l or l.endswith('?') or re.match(r'^(What|Which|Who|Where|Why|How|Name|Define|Write|Leaves|Water|Wolffia|Boiling|Date|The|He|She|We|Riya|They|Smriti|Ritu|Rohit)\b', l)):
            flush()
            q_counter += 1
            cur = {'t': 'q', 'no': f'{q_counter}.', 'text': _clean_text(l), 'options': []}
            continue

        if cur:
            mk = MARKS_TAIL.search(l)
            if mk and not cur.get('marks'):
                cur['marks'] = mk.group(1) or mk.group(2)
                l = l[:mk.start()].strip()
            if l:
                cur['text'] += ' ' + _clean_text(l)
            continue

        if blocks and blocks[-1]['t'] in ('q', 'sub', 'passage'):
            blocks[-1]['text'] += ' ' + _clean_text(l)
            continue
        blocks.append({'t': 'passage', 'text': _clean_text(l)})

    flush()
    flush_match()

    # Post-processing pass: normalize group marks (k × each = total) & senior per-question marks
    i = 0
    while i < len(blocks):
        if blocks[i]['t'] == 'title':
            j = i + 1
            q_idxs = []
            while j < len(blocks) and blocks[j]['t'] not in ('title', 'section'):
                if blocks[j]['t'] in ('q', 'mcq', 'sub'):
                    q_idxs.append(j)
                elif blocks[j]['t'] == 'vmath':
                    q_idxs.extend([j] * len(blocks[j]['pairs']))
                j += 1
            k = len(q_idxs)
            m_str = blocks[i].get('marks', '')
            # Expand single-number marks like (5) -> (5 × 1 = 5) or (12) -> (4 × 3 = 12) when divisible
            sm_only = re.fullmatch(r'\((\d+)\)', m_str.strip())
            if sm_only and k >= 2:
                tot = int(sm_only.group(1))
                if tot % k == 0 and tot // k >= 1:
                    blocks[i]['marks'] = f'({k} × {tot // k} = {tot})'
            # For Senior non-MCQ sections, propagate per-question marks [each] from (k × each = total)
            gm_m = re.fullmatch(r'\((\d+)\s*×\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)\)', blocks[i].get('marks', '').strip())
            if senior and gm_m:
                each = gm_m.group(2)
                for qi in q_idxs:
                    if blocks[qi]['t'] == 'q' and not blocks[qi].get('marks'):
                        blocks[qi]['marks'] = each
            i = j
        else:
            i += 1

    for b in blocks:
        if b['t'] in ('q', 'mcq', 'sub', 'passage', 'title'):
            b['text'] = wrap_unicode_math(b['text'], subject)
        if b['t'] == 'mcq':
            b['options'] = [wrap_unicode_math(o, subject) for o in b['options']]

    ins = ' '.join(instr).strip()
    return {
        'meta': meta,
        'instructions': ins[:1200],
        'blocks': blocks,
        'warnings': ([f'several sets found - kept the hardest: Set {chosen}'] if chosen else []),
    }
