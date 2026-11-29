"""Auto-LaTeX style equation rendering.

Mimics the 'Auto-LaTeX Equations' Google Docs add-on: every  $$ ... $$  span is replaced
by a high-quality picture of the typeset equation.  Engines (first that works wins):
  1. real LaTeX  (latex + dvipng)   -> best quality, used if installed
  2. matplotlib mathtext            -> pure Python, covers \\frac \\sqrt ^ _ \\mathrm \\circ \\rightarrow ...
"""
import io, os, re, shutil, subprocess, tempfile
from functools import lru_cache

DPI = 300

def _mathtext(tex, pt):
    from matplotlib.mathtext import MathTextParser
    from matplotlib.font_manager import FontProperties
    import matplotlib.image as mimg
    import numpy as np
    tex_c = re.sub(r'\\text\{([^}]*)\}', lambda m: r'\mathrm{' + m.group(1).replace(' ', r'\ ') + '}', tex)
    s = '$' + re.sub(r'\\frac(?![a-z])', r'\\dfrac', tex_c) + '$'
    import matplotlib
    with matplotlib.rc_context({'mathtext.fontset': 'cm'}):      # Computer Modern = the real LaTeX look
        r = MathTextParser('agg').parse(s, dpi=DPI, prop=FontProperties(size=pt + 0.5))
    arr = np.asarray(r.image)
    h, w = arr.shape[:2]
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 3] = arr          # black text, alpha = glyph coverage
    buf = io.BytesIO(); mimg.imsave(buf, rgba, format='png')
    return buf.getvalue(), w, h, int(round(r.depth))

def _real_latex(tex, pt):
    if not (shutil.which('latex') and shutil.which('dvipng')):
        raise RuntimeError('no latex')
    with tempfile.TemporaryDirectory() as d:
        open(d + '/e.tex', 'w').write(
            r'\documentclass[%dpt]{article}\usepackage{amsmath,amssymb}\usepackage[version=4]{mhchem}'
            r'\pagestyle{empty}\begin{document}$%s$\end{document}' % (int(pt), tex))
        subprocess.run(['latex', '-interaction=batchmode', 'e.tex'], cwd=d, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        out = subprocess.run(['dvipng', '-D', str(DPI), '-T', 'tight', '-bg', 'Transparent', '-z', '9',
                              '--depth', '-o', 'e.png', 'e.dvi'], cwd=d, check=True,
                             capture_output=True, text=True, timeout=30).stdout
        m = re.search(r'depth=(-?\d+)', out)
        depth = int(m.group(1)) if m else 0
        png = open(d + '/e.png', 'rb').read()
        import struct
        w, h = struct.unpack('>II', png[16:24])
        return png, w, h, depth

@lru_cache(maxsize=None)
def render(tex, pt=11.0, engine='auto'):
    """-> (png_bytes, width_px, height_px, depth_px) at DPI=300. Raises on failure."""
    tex = tex.strip()
    if engine in ('auto', 'latex'):
        try:
            return _real_latex(tex, pt)
        except Exception:
            if engine == 'latex':
                raise
    return _mathtext(tex, pt)

SPAN = re.compile(r'\$\$(.+?)\$\$', re.S)
