"""Sends the result email from the project's Gmail account."""
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

SENDER_NAME = "Resume Match Analyzer"


def one_line(value):
    """Remove line breaks and repeated spaces, so input cannot add lines or headers."""
    return " ".join(str(value).split())


def comma_list(items):
    return ", ".join(one_line(item) for item in items) or "None"


def build_report(to_email, name, track, result):
    msg = EmailMessage()
    msg["Subject"] = f"Your resume match report: {result['match_score']}/100"
    msg["From"] = formataddr((SENDER_NAME, os.environ["GMAIL_USER"]))
    msg["To"] = to_email

    tips = [one_line(tip) for tip in result["improvement_suggestions"]]
    next_steps = "Next steps:\n- " + "\n- ".join(tips) + "\n\n" if tips else ""
    msg.set_content(
        f"Hi {one_line(name)},\n\n"
        f"Track: {one_line(track)}\n"
        f"Score: {result['match_score']}/100 ({result['verdict']})\n"
        f"Matched: {comma_list(result['matched_skills'])}\n"
        f"Missing: {comma_list(result['missing_skills'])}\n\n"
        f"{next_steps}"
        "This is a learning tool. It does not promise a job or internship.\n"
    )
    return msg


def send_report(to_email, name, track, result):
    """Send the report, or raise an exception if Gmail does not accept it."""
    msg = build_report(to_email, name, track, result)
    password = os.environ["GMAIL_APP_PASSWORD"].replace(" ", "")
    # The context makes Python check that it is really talking to Gmail.
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20, context=context) as smtp:
        smtp.login(os.environ["GMAIL_USER"], password)
        smtp.send_message(msg)
