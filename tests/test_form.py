import re
from pathlib import Path

import make_pdfs
import pytest

import app as app_module

PDF = make_pdfs.text_pdf()
CONSENT = ("I agree that my details and resume are stored, processed by Google Gemini, "
           "and my result is emailed to me.")
PAGE = (Path(app_module.__file__).parent / "public" / "index.html").read_text(encoding="utf-8")


def post(client, form, data=PDF, name="resume.pdf", mime="application/pdf"):
    return client.post("/analyze", data=form, files={"resume": (name, data, mime)})


def test_valid_form_passes(client, form):
    assert post(client, form).status_code == 200


@pytest.mark.parametrize("field,value", [
    ("full_name", ""), ("full_name", "   "), ("full_name", "x" * 81), ("full_name", "Bad\x00Name"),
    ("email", ""), ("email", "nope"), ("email", "a@b"),
    ("email", "a@example.com,b@example.com"), ("email", "a@example.com\nBcc: b@example.com"),
    ("phone", ""), ("phone", "12345"), ("phone", "98765432101"), ("phone", "98765abcde"),
    ("phone", "९८७६५४३२१०"),
    ("passout_year", ""), ("passout_year", "1999"),
    ("track", ""), ("track", "other"),
    ("consent", ""), ("consent", "no"),
])
def test_bad_fields_are_rejected(client, form, field, value):
    form[field] = value
    response = post(client, form)
    assert response.status_code == 422
    assert response.json()["field"] == field


def test_missing_consent_is_rejected(client, form):
    del form["consent"]
    assert post(client, form).json()["field"] == "consent"


def test_details_are_cleaned():
    details = app_module.validate_form(
        "  Aarav   Sharma ", " Aarav@Example.COM ", "9876543210", "0", "fde", "on", "")
    assert details == {"full_name": "Aarav Sharma", "email": "aarav@example.com",
                       "phone": "9876543210", "passout_year": 0, "track": "fde",
                       "wants_internship": False}


@pytest.mark.parametrize("name,data,status", [
    ("resume.docx", PDF, 415),
    ("renamed.pdf", b"PK\x03\x04 a Word file with a new name", 415),
    ("empty.pdf", b"", 422),
])
def test_bad_files_are_rejected(client, form, name, data, status):
    response = post(client, form, data, name)
    assert response.status_code == status
    assert response.json()["field"] == "resume"


def test_size_limit_is_exactly_4_mb(client, form):
    limit = 4 * 1024 * 1024
    assert post(client, form, PDF.ljust(limit, b" ")).status_code == 200
    response = post(client, form, PDF.ljust(limit + 1, b" "))
    assert response.status_code == 413
    assert "4 MB" in response.json()["error"]


def test_missing_file_gets_a_clear_reply(client, form):
    response = client.post("/analyze", data=form)
    assert response.status_code == 422
    assert response.json()["field"] == "resume"


def test_non_form_request_does_not_crash(client):
    response = client.post("/analyze", json={"x": 1})
    assert response.status_code == 422
    assert response.json()["error"]


def test_page_and_assets_load(client):
    for path in ("/", "/style.css", "/app.js"):
        assert client.get(path).status_code == 200


def test_consent_wording_is_exact_and_unticked():
    assert CONSENT in PAGE
    boxes = re.findall(r'<input[^>]*type="checkbox"[^>]*>', PAGE)
    assert len(boxes) == 2
    assert not any("checked" in box for box in boxes)
    assert "required" in next(box for box in boxes if 'name="consent"' in box)
    assert "required" not in next(box for box in boxes if 'name="intern"' in box)


def test_page_has_tracks_notices_and_contact():
    for key, track in app_module.TRACKS.items():
        title = track["title"]
        assert f'<option value="{key}">{title}</option>' in PAGE
    # The notices must come before the upload field.
    notice = PAGE[:PAGE.index('type="file"')]
    assert "free tier" in notice
    assert "made-up sample resume" in notice
    assert "does not promise a job or internship" in notice
    assert "mailto:kaushiksahoo2003@gmail.com" in PAGE


def test_no_supabase_or_config_left():
    script = (Path(app_module.__file__).parent / "public" / "app.js").read_text(encoding="utf-8")
    for text in (PAGE, script):
        assert "supabase" not in text.lower()
        assert "config.js" not in text and "APP_CONFIG" not in text
