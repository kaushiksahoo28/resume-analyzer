import json
import smtplib

import make_pdfs
import pytest
from conftest import GOOD_REPLY
from google.genai import errors

import mailer

ADDRESS = "candidate@example.com"
RESUME = make_pdfs.text_pdf(lines=make_pdfs.NO_EXCEL_LINES)
RESULT = {**GOOD_REPLY, "match_score": 60, "verdict": "Partial Match"}

FAILURES = {
    "wrong app password": ("login_error", smtplib.SMTPAuthenticationError(
        535, b"5.7.8 Username and Password not accepted candidate@example.com")),
    "timeout": ("connect_error", TimeoutError("timed out")),
    "no internet": ("connect_error", OSError("getaddrinfo failed")),
    "refused address": ("send_error", smtplib.SMTPRecipientsRefused(
        {ADDRESS: (550, b"5.1.1 no such user")})),
    "connection dropped": ("send_error", smtplib.SMTPServerDisconnected("closed")),
}


def post(client, form, data=RESUME, **changes):
    form.update({"email": ADDRESS, **changes})
    return client.post("/analyze", data=form,
                       files={"resume": ("resume.pdf", data, "application/pdf")})


def body_of(msg):
    return msg.get_content()


def test_email_has_everything_in_the_brief(client, form, gmail):
    response = post(client, form, full_name="Ravi Testperson").json()
    assert response["email_sent"] == "Yes"
    result = response["result"]
    [msg] = gmail.sent
    assert msg["To"] == ADDRESS
    assert msg["From"] == "Resume Match Analyzer <project@example.com>"
    assert msg["Subject"] == f"Your resume match report: {result['match_score']}/100"
    body = body_of(msg)
    assert "Hi Ravi Testperson," in body
    assert "Track: Data Analytics with AI Full Stack Intern" in body
    assert f"Score: {result['match_score']}/100 ({result['verdict']})" in body
    assert f"Matched: {', '.join(result['matched_skills'])}\n" in body
    assert f"Missing: {', '.join(result['missing_skills'])}\n" in body
    for tip in result["improvement_suggestions"]:
        assert f"- {tip}" in body
    assert "This is a learning tool. It does not promise a job or internship." in body


def test_gmail_connection_settings(client, form, gmail):
    post(client, form)
    [(args, kwargs)] = gmail.connections
    assert args == ("smtp.gmail.com", 465)
    assert kwargs["timeout"] == 20
    assert kwargs["context"].check_hostname is True
    assert gmail.logins == [("project@example.com", "abcdefghijklmnop")]


@pytest.mark.parametrize("name", FAILURES)
def test_failed_email_still_shows_the_result(client, form, gmail, name):
    attribute, error = FAILURES[name]
    setattr(gmail, attribute, error)
    response = post(client, form)
    assert response.status_code == 200
    assert response.json()["email_sent"] == "No"
    assert response.json()["result"]["matched_skills"]


@pytest.mark.parametrize("setting", ["GMAIL_USER", "GMAIL_APP_PASSWORD"])
def test_missing_setting_counts_as_not_sent(client, form, gmail, monkeypatch, setting):
    monkeypatch.delenv(setting)
    response = post(client, form)
    assert response.status_code == 200
    assert response.json()["email_sent"] == "No"
    assert gmail.sent == []


def test_no_email_without_consent(client, form, gmail):
    assert post(client, form, consent="").status_code == 422
    assert gmail.connections == []


def test_no_email_when_the_pdf_or_analysis_fails(client, form, gmail, gemini):
    assert post(client, form, make_pdfs.blank_pdf()).status_code == 422
    gemini.replies = [errors.ClientError(429, {"error": {"code": 429}})]
    assert post(client, form).status_code == 503
    gemini.replies = ["not json"]
    assert post(client, form).status_code == 502
    assert gmail.connections == []


def test_blocked_repeat_sends_no_second_email(client, form, gmail):
    post(client, form)
    assert post(client, form).status_code == 429
    assert len(gmail.sent) == 1


def test_empty_lists_are_neat():
    result = {**RESULT, "matched_skills": [], "missing_skills": [], "improvement_suggestions": []}
    body = body_of(mailer.build_report(ADDRESS, "Test", "Track", result))
    assert "Matched: None\n" in body
    assert "Missing: None\n" in body
    assert "Next steps" not in body
    assert "\n\n\n" not in body


def test_line_breaks_are_removed_from_input():
    result = {**RESULT, "improvement_suggestions": ["Tip\r\nBcc: other@example.com"]}
    msg = mailer.build_report(ADDRESS, "Test\r\nBcc: other@example.com\u2028x", "Track", result)
    body = body_of(msg)
    assert "Hi Test Bcc: other@example.com x,\n" in body
    assert "- Tip Bcc: other@example.com\n" in body
    assert msg["Bcc"] is None


def test_form_name_with_line_breaks_is_flattened(client, form, gmail):
    assert post(client, form, full_name="Test\r\nCandidate").status_code == 200
    assert "Hi Test Candidate," in body_of(gmail.sent[0])


def test_names_in_other_scripts_work():
    msg = mailer.build_report(ADDRESS, "आरव शर्मा", "Track", RESULT)
    assert "Hi आरव शर्मा," in body_of(msg)
    assert msg.as_bytes()


@pytest.mark.parametrize("name", [None, *FAILURES])
def test_logs_never_contain_email_details(client, form, gmail, gemini, capfd, caplog, name):
    caplog.set_level("DEBUG")
    gemini.replies = [json.dumps({**GOOD_REPLY, "improvement_suggestions": ["Unique tip text"]})]
    if name:
        setattr(gmail, *FAILURES[name])
    post(client, form, full_name="Private Person")
    output = capfd.readouterr()
    logs = output.out + output.err + caplog.text
    assert ("Email failed:" in logs) is bool(name)
    for private in (ADDRESS, "Private Person", "abcd", "abcdefghijklmnop", "Unique tip text",
                    "project@example.com"):
        assert private not in logs
