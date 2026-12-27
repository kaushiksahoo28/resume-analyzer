import make_pdfs
import pytest

import app as app_module


def post(client, form, data):
    return client.post("/analyze", data=form,
                       files={"resume": ("resume.pdf", data, "application/pdf")})


def test_normal_pdf_text_is_read():
    text, truncated = app_module.extract_text(make_pdfs.text_pdf())
    for line in make_pdfs.LINES:
        assert line in text
    assert truncated is False


def test_exactly_five_pages_are_all_read():
    text, truncated = app_module.extract_text(make_pdfs.text_pdf(pages=5))
    assert "page number 5" in text
    assert truncated is False


def test_only_first_five_pages_are_read():
    text, truncated = app_module.extract_text(make_pdfs.text_pdf(pages=7))
    assert "page number 5" in text
    assert "page number 6" not in text
    assert truncated is True


def test_long_pdf_tells_the_user(client, form):
    response = post(client, form, make_pdfs.text_pdf(pages=7))
    assert response.status_code == 200
    assert "first 5 pages" in response.json()["message"]


def test_pdf_with_only_editing_restrictions_is_read():
    text, _ = app_module.extract_text(make_pdfs.print_restricted_pdf())
    assert "Power BI" in text


@pytest.mark.parametrize("data,words", [
    (make_pdfs.scanned_pdf(), "scanned"),
    (make_pdfs.scanned_pdf(footer="Page 1 of 1"), "scanned"),
    (make_pdfs.blank_pdf(), "blank"),
    (make_pdfs.broken_pdf(), "damaged"),
    (make_pdfs.text_pdf()[:300], "damaged"),
    (make_pdfs.locked_pdf(), "password"),
], ids=["scanned", "scanned-with-footer", "blank", "broken", "cut-off", "password"])
def test_unreadable_pdfs_get_a_clear_message(client, form, data, words):
    response = post(client, form, data)
    assert response.status_code == 422
    assert response.json()["field"] == "resume"
    assert words in response.json()["error"]


def test_unmapped_font_codes_do_not_count_as_text(client, form):
    data = make_pdfs.text_pdf(lines=["(cid:12)(cid:7)(cid:33)(cid:4)" * 3] * 5)
    assert post(client, form, data).status_code == 422
