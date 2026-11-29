"""School rules in one place - edit here, not in the code."""
import re

SCHOOL_TITLE = 'Periodic Test III'          # already printed in the template header
ROMAN = {1:'I',2:'II',3:'III',4:'IV',5:'V',6:'VI',7:'VII',8:'VIII',9:'IX',10:'X',11:'XI',12:'XII'}
INV = {v: k for k, v in ROMAN.items()}

# leading-space tweak of the "MM:" column in the header box, per subject (proportional font => empirical)
SUBJECT_GAP = {
    'hindi': 12, 'hindi (002)': 6, 'hindi core (302)': 0,
    'sanskrit': 2, 'english': 1, 'english (184)': -4, 'english core (301)': -6,
    'science': 0, 'science (086)': -4, 'social science': -3, 'social science (087)': -7, 'sst': -3,
    'computer': 3, 'computer science (083)': -8, 'mathematics': 0, 'mathematics (041)': -4, 'maths': 3,
    'physics': 3, 'physics (042)': -2, 'chemistry': 3, 'chemistry (043)': -3, 'biology': 3, 'biology (044)': -2,
    'accountancy': 0, 'accountancy (055)': -5, 'economics': 1, 'economics (030)': -4,
    'business studies': -4, 'business studies (054)': -8, 'physical education': -8, 'physical education (048)': -10,
    'it (402)': 3, 'e.v.s.': 9, 'general knowledge': -4,
}
SUBJECT_ALIASES = {
    'maths': 'Mathematics', 'math': 'Mathematics', 'sst': 'Social Science', 'sci': 'Science',
    'comp': 'Computer', 'pe': 'Physical Education', 'bst': 'Business Studies',
    'eco': 'Economics', 'acc': 'Accountancy', 'bio': 'Biology', 'chem': 'Chemistry',
    'phy': 'Physics', 'it': 'IT (402)', 'evs': 'E.V.S.', 'e.v.s': 'E.V.S.', 'e.v.s.': 'E.V.S.',
    'gk': 'General Knowledge', 'g.k': 'General Knowledge', 'g.k.': 'General Knowledge',
    'hin': 'Hindi', 'eng': 'English', 'san': 'Sanskrit',
}

CBSE_CODES_9_10 = {
    'science': 'Science (086)', 'mathematics': 'Mathematics (041)',
    'english': 'English (184)', 'hindi': 'Hindi (002)',
    'social science': 'Social Science (087)', 'it (402)': 'IT (402)',
}
CBSE_CODES_11_12 = {
    'economics': 'Economics (030)', 'hindi': 'Hindi Core (302)', 'hindi core': 'Hindi Core (302)',
    'english': 'English Core (301)', 'english core': 'English Core (301)',
    'mathematics': 'Mathematics (041)', 'physics': 'Physics (042)',
    'chemistry': 'Chemistry (043)', 'biology': 'Biology (044)',
    'accountancy': 'Accountancy (055)', 'business studies': 'Business Studies (054)',
    'computer': 'Computer Science (083)', 'computer science': 'Computer Science (083)',
    'physical education': 'Physical Education (048)',
}

def subject_with_code(cls, subject):
    """Append standard CBSE subject code for senior classes (IX-XII) if not already present."""
    if '(' in subject:
        return subject
    n = INV.get(cls, 0)
    low = subject.lower().strip()
    if n in (9, 10) and low in CBSE_CODES_9_10:
        return CBSE_CODES_9_10[low]
    if n in (11, 12) and low in CBSE_CODES_11_12:
        return CBSE_CODES_11_12[low]
    return subject

def norm_class(c):
    """'7' / '7th' / 'VII' / '7A' / 'VII A' / '3.B.' -> ('VII', 'A' or '')"""
    c = str(c).strip().upper().replace('CLASS', '').replace('_', ' ').replace('.', ' ').strip()
    c = re.sub(r'\s+', ' ', c)
    m = re.match(r'^(\d{1,2})(?:ST|ND|RD|TH)?\s*([A-F]?)$', c)
    if m: return ROMAN[int(m.group(1))], m.group(2)
    m = re.match(r'^(XII|XI|X|IX|VIII|VII|VI|IV|V|III|II|I)\s*([A-F]?)$', c)
    if m: return m.group(1), m.group(2)
    raise ValueError(f'cannot understand class: {c!r}')

# ---- three versions; the class you pick decides which one is used -------------------------------------
# The HEADER is identical for every class (same template, same place). Only body size/spacing/writing room differ.
PROFILES = {
    'kindergarten': {'classes': ('I', 'II', 'III', 'IV'), 'template': 'school_template.docx', 'header': 'box',
                     'font_pt': 12, 'space': 1.0, 'ans_line': 420, 'extra_lines': 0,
                     'answer_space': True, 'colon_titles': False, 'bold_titles': False, 'page_number': True,
                     'label': 'Kindergarten (Class 1-4): clean 12pt text, regular Q-titles, bold right marks, answer lines'},
    'junior': {'classes': ('V', 'VI', 'VII', 'VIII'), 'template': 'school_template.docx', 'header': 'box',
               'font_pt': 11.5, 'space': 1.0, 'ans_line': 380, 'extra_lines': 0,
               'answer_space': True, 'colon_titles': False, 'bold_titles': True, 'page_number': True,
               'label': 'Junior (Class 5-8): text 11.5pt, normal spacing, answer lines (not for Class 8)'},
    'senior': {'classes': ('IX', 'X', 'XI', 'XII'), 'template': 'school_template.docx', 'header': 'box',
               'font_pt': 11, 'space': 0.70, 'ans_line': 360, 'extra_lines': 0,
               'answer_space': False, 'colon_titles': True, 'bold_titles': True, 'page_number': False,
               'label': 'Senior (Class 9-12): text 11pt, compact, colon titles, CBSE codes, bold right marks, no answer space'},
}

def profile_for(cls, override=None):
    if override: return override, PROFILES[override]
    for k, v in PROFILES.items():
        if cls in v['classes']: return k, v
    raise ValueError(cls)

def class_label(cls, sec): return cls + (' ' + sec if sec else '')
def is_senior(cls, profile=None):  return profile_for(cls, profile)[1]['colon_titles']
def default_answer_space(cls, profile=None):
    return INV[cls] <= 7 and profile_for(cls, profile)[1]['answer_space'] or (profile == 'kindergarten')

def default_time(cls, mm):
    mm = int(float(mm))
    if INV[cls] <= 8 or mm <= 20: return '40 Minutes'
    return '40 Minutes' if mm <= 30 else '1 Hr 30 Min'

def subject_gap(subject):
    s = subject.lower()
    if s in SUBJECT_GAP: return SUBJECT_GAP[s]
    return round((11 - len(subject)) * 0.5)

def default_instruction(cls, subject):
    if 'hindi' in subject.lower():
        if INV.get(cls, 0) <= 4:
            return 'सभी प्रश्नों के उत्तर साफ़ व सुव्यवस्थित लिखिए।'
        return 'सभी प्रश्न अनिवार्य हैं। प्रश्नों को ध्यानपूर्वक पढ़ें और उत्तर स्पष्ट एवं पूर्ण लिखें।'
    if INV.get(cls, 0) <= 4:
        return 'Read all questions carefully and attempt all questions.'
    return 'All questions are compulsory. Read all questions carefully and write neat, complete answers.'

# senior-class section titles (colon style)
def colon_title(text):
    if re.match(r'^प्रश्न\s*\d+', text.strip()):
        return text.strip()
    t = re.sub(r'^(q\.?\s*\d+|question\s*\d+)\s*[.:)\-–]?\s*', '', text.strip(), flags=re.I).rstrip(':. ').strip(); l = t.lower()
    rules = [(r'case|passage based|source', 'Case-based question:'),
             (r'multiple choice|mcq|choose the correct|select the correct|tick', 'Select the correct option:'),
             (r'fill', 'Fill in the blanks:'), (r'true|false', 'Write True or False:'),
             (r'match', 'Match the following:'),
             (r'very short|brief', 'Answer in brief:'), (r'short', 'Answer in short:'),
             (r'long|detail|essay|descriptive', 'Answer in detail:')]
    for pat, out in rules:
        if re.search(pat, l): return out
    return t + ':'

EXAMS = [
    'Periodic Test I',
    'Periodic Test II',
    'Periodic Test III',
    'Periodic Test IV',
    'Half Yearly Examination',
    'Annual Examination',
]

SESSIONS = ['2025-26', '2026-27', '2027-28', '2028-29']

SUBJECTS_LIST = [
    'Mathematics', 'Science', 'English', 'Hindi', 'Sanskrit',
    'Social Science', 'Computer', 'E.V.S.', 'General Knowledge',
    'Physics', 'Chemistry', 'Biology', 'Economics',
    'Accountancy', 'Business Studies', 'Physical Education', 'IT (402)',
]
