"""Builds the three made-up resumes and sample_applicants.xlsx.

Run from the project folder: python samples/make_samples.py

Everything here is TEST DATA. The lists, scores, verdicts and summaries come from the app's own
checklist rules. A hand-written reply takes the place of Gemini, so a live score can differ.
"""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402
import storage  # noqa: E402

LABEL = "TEST DATA - made-up resume, not a real person"

SAMPLES = [
    {
        "file": "test_strong_resume.pdf",
        "timestamp": "2026-12-28 10:00:00",
        "name": "TEST DATA - Strong Sample",
        "email": "strong.sample@example.com",
        "phone": "0000000001",
        "track": "data-analytics",
        "internship": True,
        "sections": {
            "Education": ["B.Tech in Computer Science, 2026, Sample College (made up)"],
            "Skills": ["Excel (pivot tables, lookups), SQL (joins, CTEs, window functions), Power BI, DAX",
                       "Python, Pandas, NumPy, prompt engineering, Gemini API, HTML, CSS, FastAPI"],
            "Projects": [
                "Sales dashboard: cleaned 5,000 sample rows with Pandas and built a Power BI report "
                "with DAX measures",
                "Feedback summariser: a FastAPI page that sends sample comments to the Gemini API and "
                "checks the JSON reply",
                "Student marks tracker: Excel workbook with pivot tables, plus SQL queries for "
                "monthly trends",
            ],
            "Links": ["GitHub portfolio: github.com/example (made up)"],
        },
        "gemini_score": 92,
        "strengths": ["Built a Power BI dashboard with DAX measures",
                      "Used the Gemini API in a working web page"],
        "tips": ["Add JavaScript to make the web projects interactive",
                 "Write a short case study for the sales dashboard"],
    },
    {
        "file": "test_partial_resume.pdf",
        "timestamp": "2026-12-28 10:10:00",
        "name": "TEST DATA - Partial Sample",
        "email": "partial.sample@example.com",
        "phone": "0000000002",
        "track": "fde",
        "internship": True,
        "sections": {
            "Education": ["BCA, 2026, Sample College (made up)"],
            "Skills": ["Python, Flask, REST APIs, JSON, MySQL, HTML, CSS, JavaScript, Git"],
            "Projects": [
                "Library app: Flask and MySQL site with REST APIs that return JSON",
                "Support helper: small Python script that calls an LLM API, with three tested prompts",
            ],
            "Activities": ["Presented the library app to classmates"],
        },
        "gemini_score": 60,
        "strengths": ["Built a Flask and MySQL app with REST APIs"],
        "tips": ["Deploy the library app to a cloud platform and keep its keys in environment variables",
                 "Automate an Excel report with openpyxl",
                 "Build a small data pipeline and an LLM evaluation test set"],
    },
    {
        "file": "test_needs_upskilling_resume.pdf",
        "timestamp": "2026-12-28 10:20:00",
        "name": "TEST DATA - Needs Upskilling Sample",
        "email": "upskilling.sample@example.com",
        "phone": "0000000003",
        "track": "data-analytics",
        "internship": False,
        "sections": {
            "Education": ["B.Com, 2026, Sample College (made up)"],
            "Skills": ["MS Excel (basic formulas), MS Word, typing, teamwork"],
            "Projects": ["Monthly expense sheet in Excel for a college club"],
            "Activities": ["Helped to organise the college fest"],
        },
        "gemini_score": 18,
        "strengths": ["Kept a monthly expense sheet in Excel"],
        "tips": ["Start with SQL joins and aggregations on a free sample dataset",
                 "Learn Python basics, then Pandas and NumPy",
                 "Build one simple Power BI dashboard with a few DAX measures",
                 "Try prompt engineering with the Gemini API in a small script"],
    },
]


def write_resume(sample):
    styles = getSampleStyleSheet()
    parts = [Paragraph(LABEL, styles["Heading4"]), Paragraph(sample["name"], styles["Title"]),
             Paragraph(f"{sample['email']} | {sample['phone']}", styles["Normal"]), Spacer(1, 12)]
    for title, lines in sample["sections"].items():
        parts.append(Paragraph(title, styles["Heading2"]))
        parts += [Paragraph(line, styles["BodyText"]) for line in lines]
    path = ROOT / "samples" / sample["file"]
    SimpleDocTemplate(str(path), pagesize=A4, title=LABEL, author="Test data", invariant=1).build(parts)
    return path


def make_row(sample):
    """Send the sample through the app's own code, apart from Gemini, Gmail and the Sheet."""
    applicant = app_module.validate_form(
        sample["name"], sample["email"], sample["phone"], "2026", sample["track"], "on",
        "on" if sample["internship"] else "")
    text, _ = app_module.extract_text((ROOT / "samples" / sample["file"]).read_bytes())
    reply = {"match_score": sample["gemini_score"], "verdict": "", "matched_skills": [],
             "missing_skills": [], "strengths": sample["strengths"],
             "improvement_suggestions": sample["tips"], "summary": ""}
    result = app_module.apply_checklist(reply, text, sample["track"])
    title = app_module.TRACKS[sample["track"]]["title"]
    # "No" is true: these example.com addresses were never emailed.
    row = storage.build_row(applicant, title, result, sample["file"], "No")
    row[0] = sample["timestamp"]
    return row


if __name__ == "__main__":
    for item in SAMPLES:
        write_resume(item)
    titles = [info["title"] for info in app_module.TRACKS.values()]
    rows = [make_row(item) for item in SAMPLES]
    (ROOT / "sample_applicants.xlsx").write_bytes(storage.build_workbook(rows, titles))
    for line in rows:
        print(line[1], "|", line[8], line[9], "| missing:", line[11])
