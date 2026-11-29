"""Optional LibreOffice checks: page count + header wrap, with automatic retry (tighter spacing / header gaps)."""
import os, re, shutil, subprocess, tempfile

def have_soffice(): return bool(shutil.which('soffice') or shutil.which('libreoffice'))

def to_pdf(docx):
    d = tempfile.mkdtemp()
    prof = tempfile.mkdtemp(prefix='lo_prof_')
    env = {**os.environ, 'HOME': '/tmp', 'TMPDIR': '/tmp'}
    subprocess.run([shutil.which('soffice') or 'libreoffice', f'-env:UserInstallation=file://{prof}', '--headless', '--convert-to', 'pdf', '--outdir', d, docx],
                   capture_output=True, timeout=45, env=env)
    return os.path.join(d, os.path.splitext(os.path.basename(docx))[0] + '.pdf')

def inspect(docx):
    pdf = to_pdf(docx)
    if not os.path.exists(pdf): return None
    pages = 1
    if shutil.which('pdfinfo'):
        m = re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout); pages = int(m.group(1)) if m else 1
    txt = subprocess.run(['pdftotext', '-layout', '-f', '1', '-l', '1', pdf, '-'], capture_output=True, text=True).stdout if shutil.which('pdftotext') else ''
    line = next((l for l in txt.splitlines() if 'Subject:' in l), '')
    header_ok = bool(re.search(r'Time:.*(Minutes?|Min|Hours?|Hrs?)\s*$', line)) if txt else True
    return {'pages': pages, 'header_ok': header_ok, 'pdf': pdf}
