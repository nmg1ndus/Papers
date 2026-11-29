# Vihan Paper Studio

**Vihan Vidyapeeth** के लिए ऑल-इन-वन Question Paper Generator (`paper2json` + `paper_tool` मर्ज्ड)।

रफ़ पेपर (`.docx`, `.pdf`, `.txt`, `.json`, फोटो) अपलोड करें → **Class**, **Subject**, **Exam** (Periodic Test I–IV, Half Yearly, Annual) और **Session** चुनें → **Generate** दबाएं और स्कूल के असली हेडर, बराबर स्पेसिंग और LaTeX समीकरणों वाला प्रिंट-रेडी **DOCX** (और एडिटेबल **JSON**) डाउनलोड करें।

## Features
- **Web App (`app.py`)**: मोबाइल व डेस्कटॉप पर आसान अपलोड, ड्रॉपडाउन चयन (Class I–XII, Subject, Exam PT-I से PT-IV / Half Yearly / Annual, Session), QA वार्निंग्स और 1-क्लिक DOCX/JSON डाउनलोड।
- **Unified CLI (`cli.py`)**: एक ही कमांड में सिंगल फाइल, पूरा फोल्डर या `.zip` बैच प्रोसेस करें (`_report.csv` सहित)।
- **Hybrid AI + Offline Engine**: `GEMINI_API_KEY` (`AIza...` या Vertex `AQ....`) या `ANTHROPIC_API_KEY` होने पर AI से सटीक JSON (यूनिट सहित `$$LaTeX$$`, सादे टेक्स्ट में मार्क्स, टीचर की गलतियों की `warnings`); की न होने पर ऑफलाइन रूल-बेस्ड पार्सर।
- **Equal-Gap Dynamic Header**: विषय का नाम छोटा (`Hindi`) हो या लंबा (`Physical Education (048)`), `Class`, `Subject`, `MM` और `Time` के बीच हमेशा बराबर स्पेसिंग।

## Quick Start (Local)
```bash
pip install -r requirements.txt
cp .env.example .env   # add your GEMINI_API_KEY
python app.py
```
अब ब्राउज़र में खोलें: `http://localhost:8000`

## CLI Usage (Batch / Single File)
```bash
# Single paper
python cli.py "Class_10_Maths.pdf" --class 10 --subject Mathematics --exam "Half Yearly Examination" --session 2026-27 --mm 80 --time "3 Hours"

# Whole folder or ZIP -> DOCX + JSON + _report.csv + bundled ZIP
python cli.py Class_1_&_2.zip -o output --exam "Periodic Test III" --session 2026-27 --zip Class_1_2_Final.zip
```

## Push to GitHub
```bash
git init
git add .
git commit -m "Initial commit: Vihan Paper Studio"
git branch -M main
git remote add origin https://github.com/<your-username>/vihan-paper-studio.git
git push -u origin main
```

## Free Cloud Deployment (Render / Hugging Face Spaces)
- **Hugging Face Spaces (Docker)**: नया Docker Space बनाएँ, इस GitHub रेपो को कनेक्ट करें, और Space Settings → Secrets में `GEMINI_API_KEY` जोड़ दें (`Dockerfile` पहले से पोर्ट `7860` और LibreOffice के साथ तैयार है)।
- **Render**: New Web Service → इस GitHub रेपो को चुनें → Environment: **Docker** → `GEMINI_API_KEY` एनवायरनमेंट वेरिएबल जोड़ें और Deploy करें।
