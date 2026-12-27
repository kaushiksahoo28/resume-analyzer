"""Saves rows to the Google Sheet and builds applicants.xlsx from them."""
import io
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

COLUMNS = [
    "timestamp", "full_name", "email", "phone", "passout_year", "target_track",
    "wants_internship", "consent_given", "match_score", "verdict", "matched_skills",
    "missing_skills", "ai_summary", "resume_file", "email_sent",
]
NUMBER_COLUMNS = {"passout_year", "match_score"}
VERDICTS = ["Strong Match", "Partial Match", "Needs Upskilling"]
IST = timezone(timedelta(hours=5, minutes=30))
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
SHEET_TIMEOUT = 20


def sheet_call(payload):
    body = {**payload, "secret": os.environ["SHEET_SECRET"]}
    response = requests.post(os.environ["SHEET_WEBHOOK_URL"], json=body, timeout=SHEET_TIMEOUT)
    response.raise_for_status()
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError("Google Sheet rejected the request")
    return data


def run_within(seconds, func, *args):
    """Run func, but stop waiting after this many seconds and raise TimeoutError."""
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        return executor.submit(func, *args).result(timeout=seconds)
    finally:
        executor.shutdown(wait=False)


def file_name_only(name):
    """The uploaded file's name without folders, line breaks or excess length."""
    return " ".join(re.split(r"[\\/]", name)[-1].split())[-120:]


def build_row(applicant, track_title, result, resume_file, email_sent):
    """One Sheet row, in the same order as COLUMNS."""
    values = {
        "timestamp": datetime.now(IST).strftime(TIME_FORMAT),
        "full_name": applicant["full_name"],
        "email": applicant["email"],
        "phone": applicant["phone"],
        "passout_year": applicant["passout_year"],
        "target_track": track_title,
        "wants_internship": "Yes" if applicant["wants_internship"] else "No",
        "consent_given": "Yes",  # the form is refused without it
        "match_score": result["match_score"],
        "verdict": result["verdict"],
        "matched_skills": ", ".join(result["matched_skills"]),
        "missing_skills": ", ".join(result["missing_skills"]),
        "ai_summary": result["summary"],
        "resume_file": file_name_only(resume_file),
        "email_sent": email_sent,
    }
    return [values[column] for column in COLUMNS]


def save_row(row):
    sheet_call({"action": "append", "row": row})


def list_rows():
    """Return the saved rows without the heading row."""
    rows = sheet_call({"action": "list"})["rows"]
    if not rows or rows[0][:len(COLUMNS)] != COLUMNS:
        raise RuntimeError("Sheet headings do not match")
    return [row for row in rows[1:] if any(value != "" for value in row)]


def parse_time(value):
    """Read our own text format, or the UTC form Google uses for real date cells."""
    value = str(value)
    try:
        return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=IST)
    except ValueError:
        pass
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment.astimezone(IST) if moment.tzinfo else moment.replace(tzinfo=IST)


def seconds_since_last(email):
    """Seconds since this email's newest saved row, or None if there is none."""
    times = [parse_time(row[0]) for row in list_rows() if str(row[2]).strip().lower() == email]
    times = [moment for moment in times if moment]
    if not times:
        return None
    return max(0, (datetime.now(IST) - max(times)).total_seconds())


def clean_value(column, value):
    """Prepare one Sheet value for Excel."""
    if column == "timestamp":
        moment = parse_time(value)
        return moment.strftime(TIME_FORMAT) if moment else clean_value("", value)
    if column in NUMBER_COLUMNS and isinstance(value, str) and re.fullmatch(r"[0-9]{1,4}", value):
        return int(value)
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)
    return value


def build_workbook(rows, track_titles):
    """Return applicants.xlsx as bytes: a Submissions sheet and a Summary sheet."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Submissions"
    sheet.append(COLUMNS)
    for row in rows:
        padded = (list(row) + [""] * len(COLUMNS))[:len(COLUMNS)]
        sheet.append([clean_value(column, value) for column, value in zip(COLUMNS, padded)])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # never run text as a formula
                cell.quotePrefix = True  # and keep it as text if someone edits the cell
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = 22
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    summary = book.create_sheet("Summary")
    # Every value here is one of our own constants, never submitted text.
    summary.append(["Summary", "Value"])
    summary.append(["Total submissions", "=COUNTA(Submissions!A:A)-1"])
    summary.append(["Average match score", "=IFERROR(ROUND(AVERAGE(Submissions!I:I),1),0)"])
    summary.append([])
    summary.append(["Verdict", "Count"])
    for verdict in VERDICTS:
        summary.append([verdict, f"=COUNTIF(Submissions!J:J,A{summary.max_row + 1})"])
    summary.append([])
    summary.append(["Track", "Count"])
    for title in track_titles:
        summary.append([title, f"=COUNTIF(Submissions!F:F,A{summary.max_row + 1})"])
    for row in summary:
        if row[1].value in ("Value", "Count"):
            row[0].font = row[1].font = Font(bold=True)
    summary.column_dimensions["A"].width = 46
    summary.column_dimensions["B"].width = 12
    book.calculation.fullCalcOnLoad = True  # Excel works out the formulas when it opens

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
