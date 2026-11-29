"""End-to-end automated test suite for Vihan Paper Studio (Web API + Pipeline + CLI)."""
import io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from app import app
from paper_studio import config as C, pipeline

client = TestClient(app)


class TestVihanPaperStudio(unittest.TestCase):
    def test_index_and_options(self):
        r = client.get("/")
        self.assertEqual(r.status_code, 200)
        for exam in C.EXAMS:
            self.assertIn(exam, r.text)
        self.assertIn("add_answer_space", r.text)
        self.assertIn("show_page_number", r.text)
        opt = client.get("/api/options").json()
        self.assertEqual(opt["exams"], [
            "Periodic Test I", "Periodic Test II", "Periodic Test III",
            "Periodic Test IV", "Half Yearly Examination", "Annual Examination",
        ])
        self.assertIn("2026-27", opt["sessions"])

    def test_upload_generate_and_download_json(self):
        tpl = (ROOT / "paper_studio" / "paper_template.json").read_bytes()
        r = client.post(
            "/api/generate",
            files={"file": ("sample.json", io.BytesIO(tpl), "application/json")},
            data={
                "cls": "X",
                "subject": "Mathematics",
                "exam": "Annual Examination",
                "session": "2027-28",
                "mm": "80",
                "time_str": "3 Hours",
                "mode": "offline",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["meta"]["exam"], "Annual Examination, 2027-28")
        self.assertEqual(body["display_subject"], "Mathematics (041)")

        # Download DOCX & verify XML contents
        d_res = client.get(body["docx_url"])
        self.assertEqual(d_res.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(d_res.content)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertIn("Annual Examination, 2027-28", xml)
        self.assertIn("Subject: Mathematics (041)", xml)
        self.assertIn("MM: 80", xml)
        self.assertIn("Time: 3 Hours", xml)

        # Download JSON & verify valid JSON
        j_res = client.get(body["json_url"])
        self.assertEqual(j_res.status_code, 200)
        jdata = json.loads(j_res.content.decode("utf-8"))
        self.assertEqual(jdata["meta"]["class"], "X")

    def test_upload_raw_txt_paper_half_yearly(self):
        raw = (
            "Q1. Choose the correct answer. (2 x 1 = 2)\n"
            "1. Which planet is known as the Red Planet?\n"
            "(a) Earth (b) Mars (c) Venus (d) Saturn\n"
            "2. Water boils at?\n"
            "(a) 50°C (b) 100°C (c) 0°C (d) 80°C\n"
        ).encode("utf-8")
        r = client.post(
            "/api/generate",
            files={"file": ("rough_sci.txt", io.BytesIO(raw), "text/plain")},
            data={
                "cls": "V",
                "subject": "Science",
                "exam": "Half Yearly Examination",
                "session": "2026-27",
                "mm": "20",
                "mode": "offline",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["question_count"], 2)
        d_res = client.get(body["docx_url"])
        self.assertEqual(d_res.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(d_res.content)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertIn("Half Yearly Examination, 2026-27", xml)
        self.assertIn("Class: V", xml)


if __name__ == "__main__":
    unittest.main()
