import io
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import make_pdfs
import pytest
from conftest import sheet_reply
from openpyxl import load_workbook

import app as app_module
import storage

RESUME = make_pdfs.text_pdf(lines=make_pdfs.NO_EXCEL_LINES)
BRIEF_COLUMNS = ("timestamp full_name email phone passout_year target_track wants_internship "
                 "consent_given match_score verdict matched_skills missing_skills ai_summary "
                 "resume_file email_sent").split()
TITLES = [info["title"] for info in app_module.TRACKS.values()]
KEY = {"X-Admin-Key": "fake-admin-key"}
PUBLIC = Path(app_module.__file__).parent / "public"
SHEET_FAILURES = {
    "no internet": storage.requests.ConnectionError("https://sheet.example.com/private-id"),
    "wrong secret": sheet_reply({"ok": False}),
    "web page instead of JSON": sheet_reply("<html>Sign in</html>"),
    "server error": sheet_reply({}, 500),
}


def post(client, form, name="ravi.pdf", **changes):
    form.update(changes)
    return client.post("/analyze", data=form, files={"resume": (name, RESUME, "application/pdf")})


def ist_now(**ago):
    zone = timezone(timedelta(hours=5, minutes=30))
    return (datetime.now(zone) - timedelta(**ago)).strftime("%Y-%m-%d %H:%M:%S")


def row(**changes):
    values = dict.fromkeys(BRIEF_COLUMNS, "x")
    values.update(timestamp="2026-12-26 14:30:05", passout_year=2026, match_score=60,
                  target_track=TITLES[0], verdict="Partial Match", **changes)
    return [values[column] for column in BRIEF_COLUMNS]


# --- Saving --------------------------------------------------------------------

def test_columns_match_the_brief():
    assert storage.COLUMNS == BRIEF_COLUMNS
    assert len(storage.COLUMNS) == 15


def test_one_complete_row_is_saved(client, form, sheet):
    body = post(client, form, full_name="Ravi  Testperson", email="Ravi@Example.com", intern="on").json()
    assert body["saved"] == "Yes"
    assert len(sheet.rows) == 2
    saved = dict(zip(BRIEF_COLUMNS, sheet.rows[1]))
    result = body["result"]
    age = datetime.now(storage.IST) - storage.parse_time(saved.pop("timestamp"))
    assert timedelta(seconds=-1) <= age < timedelta(seconds=30)
    assert saved == {
        "full_name": "Ravi Testperson", "email": "ravi@example.com", "phone": "9876543210",
        "passout_year": 2026, "target_track": TITLES[0], "wants_internship": "Yes",
        "consent_given": "Yes", "match_score": result["match_score"], "verdict": result["verdict"],
        "matched_skills": ", ".join(result["matched_skills"]),
        "missing_skills": ", ".join(result["missing_skills"]),
        "ai_summary": result["summary"], "resume_file": "ravi.pdf", "email_sent": "Yes"}


def test_failed_email_is_saved_as_no(client, form, sheet, gmail):
    gmail.login_error = OSError("x")
    post(client, form)
    assert sheet.rows[1][-1] == "No"
    assert sheet.rows[1][6] == "No"  # the optional internship box was not ticked


def test_nothing_is_saved_when_the_analysis_fails(client, form, sheet, gemini):
    gemini.replies = ["not json"]
    assert post(client, form).status_code == 502
    assert len(sheet.rows) == 1


@pytest.mark.parametrize("name", SHEET_FAILURES)
def test_failed_save_still_shows_the_result(client, form, sheet, name):
    sheet.append_error = SHEET_FAILURES[name]
    response = post(client, form)
    assert response.status_code == 200
    assert response.json()["saved"] == "No"
    assert response.json()["result"]["matched_skills"]


def test_slow_save_does_not_hold_up_the_result(client, form, monkeypatch):
    monkeypatch.setattr(app_module, "SHEET_SAVE_SECONDS", 0.2)
    release = threading.Event()
    monkeypatch.setattr(storage, "save_row", lambda _row: release.wait(5))
    start = time.perf_counter()
    response = post(client, form)
    elapsed = time.perf_counter() - start
    release.set()
    assert response.json()["saved"] == "Unsure"
    assert elapsed < 3


@pytest.mark.parametrize("given,expected", [
    ("cv.pdf", "cv.pdf"), ("C:\\Users\\me\\cv.pdf", "cv.pdf"), ("../../cv.pdf", "cv.pdf"),
    ("my\r\ncv.pdf", "my cv.pdf")])
def test_resume_file_name_is_cleaned(given, expected):
    assert storage.file_name_only(given) == expected


# --- Repeat limit from the Sheet --------------------------------------------------

def test_recent_sheet_row_blocks_a_repeat(client, form, sheet, gemini, gmail):
    sheet.rows.append(row(email="test@example.com"))
    sheet.rows[-1][0] = ist_now(seconds=60)
    response = post(client, form)
    assert response.status_code == 429
    assert "4 minutes" in response.json()["error"]
    assert not gemini.calls and not gmail.connections and len(sheet.rows) == 2


@pytest.mark.parametrize("email,minutes", [("test@example.com", 6), ("other@example.com", 1)])
def test_old_or_other_rows_do_not_block(client, form, sheet, email, minutes):
    sheet.rows.append(row(email=email))
    sheet.rows[-1][0] = ist_now(minutes=minutes)
    assert post(client, form).status_code == 200


def test_google_date_cells_are_understood():
    assert storage.parse_time("2026-12-26T09:00:05.000Z") == storage.parse_time("2026-12-26 14:30:05")
    assert storage.parse_time("not a date") is None


@pytest.mark.parametrize("name", SHEET_FAILURES)
def test_failed_check_falls_back_to_memory(client, form, sheet, name):
    sheet.list_error = SHEET_FAILURES[name]
    assert post(client, form).status_code == 200
    assert post(client, form).status_code == 429


def test_slow_check_does_not_block(client, form, monkeypatch):
    monkeypatch.setattr(app_module, "SHEET_CHECK_SECONDS", 0.2)
    release = threading.Event()
    monkeypatch.setattr(storage, "seconds_since_last", lambda _email: release.wait(5))
    start = time.perf_counter()
    assert post(client, form).status_code == 200
    elapsed = time.perf_counter() - start
    release.set()
    assert elapsed < 3


# --- Admin download -----------------------------------------------------------------

@pytest.mark.parametrize("headers,words", [
    ({}, "required"), ({"X-Admin-Key": ""}, "required"),
    ({"X-Admin-Key": "wrong"}, "not correct"), ({"X-Admin-Key": "fake-admin-key2"}, "not correct"),
    ({"X-Admin-Key": "clé".encode("latin-1")}, "not correct"),
])
def test_missing_or_wrong_key_is_refused(client, sheet, headers, words):
    response = client.get("/export-excel", headers=headers)
    assert response.status_code == 401
    assert words in response.json()["error"]
    assert not sheet.calls


def test_key_in_the_address_is_not_accepted(client):
    for query in ("x_admin_key", "X-Admin-Key", "key"):
        assert client.get(f"/export-excel?{query}=fake-admin-key").status_code == 401


def test_no_key_configured_means_no_access(client, monkeypatch):
    monkeypatch.delenv("ADMIN_KEY")
    assert client.get("/export-excel", headers=KEY).status_code == 401


def test_download(client, sheet):
    sheet.rows += [row(), row()]
    response = client.get("/export-excel", headers=KEY)
    assert response.status_code == 200
    assert 'filename="applicants.xlsx"' in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Submissions", "Summary"]
    rows = list(book["Submissions"].values)
    assert list(rows[0]) == BRIEF_COLUMNS
    assert rows[1:] == [tuple(row())] * 2


@pytest.mark.parametrize("name", SHEET_FAILURES)
def test_sheet_failure_gives_a_clear_admin_message(client, sheet, name):
    sheet.list_error = SHEET_FAILURES[name]
    response = client.get("/export-excel", headers=KEY)
    assert response.status_code == 502
    assert "Could not read the Google Sheet" in response.json()["error"]


def test_wrong_headings_are_reported(client, sheet):
    sheet.rows[0] = ["name", "email"]
    assert client.get("/export-excel", headers=KEY).status_code == 502


@pytest.mark.parametrize("attack", [
    "=1+1", '=HYPERLINK("https://bad.example.com","x")', "+1", "-1", "@SUM(A1)", "=cmd|' /C calc'!A0"])
def test_submitted_text_never_becomes_a_formula(attack):
    data = storage.build_workbook([row(full_name=attack, resume_file=attack)], TITLES)
    sheet = load_workbook(io.BytesIO(data))["Submissions"]
    for cell in (sheet["B2"], sheet["N2"]):
        assert cell.value == attack
        assert cell.data_type == "s"
        assert cell.quotePrefix
    assert not any(cell.data_type == "f" for line in sheet for cell in line)


def test_summary_uses_formulas():
    summary = load_workbook(io.BytesIO(storage.build_workbook([row()], TITLES)))["Summary"]
    cells = {line[0].value: line[1].value for line in summary if line[0].value}
    assert cells["Total submissions"].startswith("=COUNTA(Submissions!")
    assert "AVERAGE(Submissions!I:I)" in cells["Average match score"]
    for label in storage.VERDICTS + TITLES:
        assert cells[label].startswith("=COUNTIF(Submissions!")


def test_odd_values_do_not_break_the_file():
    lines = [row(full_name="bad\x07char"), ["2026-12-26T09:00:05.000Z", "short row"]]
    sheet = load_workbook(io.BytesIO(storage.build_workbook(lines, TITLES)))["Submissions"]
    assert sheet["B2"].value == "badchar"
    assert sheet["A3"].value == "2026-12-26 14:30:05"


def test_admin_page_never_stores_or_exposes_the_key():
    page = (PUBLIC / "admin.html").read_text(encoding="utf-8")
    script = (PUBLIC / "admin.js").read_text(encoding="utf-8")
    [field] = re.findall(r"<input[^>]*>", page)
    assert "name=" not in field and 'type="password"' in field
    assert '"X-Admin-Key": key' in script
    assert not re.search(r"localStorage|sessionStorage|cookie|\?key|console", script)


# --- Logs -------------------------------------------------------------------------------

@pytest.mark.parametrize("failure", [None, *SHEET_FAILURES])
def test_logs_never_contain_private_data(client, form, sheet, capfd, caplog, failure):
    caplog.set_level("DEBUG")
    if failure:
        sheet.list_error = sheet.append_error = SHEET_FAILURES[failure]
    post(client, form, full_name="Private Person", email="private@example.com", phone="9123456780")
    client.get("/export-excel", headers=KEY)
    output = capfd.readouterr()
    logs = output.out + output.err + caplog.text
    for private in ("Private Person", "private@example.com", "9123456780", "sheet.example.com",
                    "private-id", "fake-sheet-secret", "fake-admin-key"):
        assert private not in logs
