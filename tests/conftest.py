import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import dotenv
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Tests must never read the real .env or use real keys.
dotenv.load_dotenv = lambda *args, **kwargs: False
for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "GMAIL_USER", "GMAIL_APP_PASSWORD",
             "SHEET_WEBHOOK_URL", "SHEET_SECRET", "ADMIN_KEY", "RATE_LIMIT_SECONDS", "VERCEL",
             "GOOGLE_API_KEY", "GOOGLE_GEMINI_BASE_URL"):
    os.environ.pop(name, None)

from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402
import mailer  # noqa: E402
import storage  # noqa: E402


@pytest.fixture
def client():
    return TestClient(app_module.app)


@pytest.fixture
def form():
    return {
        "full_name": "Test Candidate",
        "email": "test@example.com",
        "phone": "9876543210",
        "passout_year": "2026",
        "track": "data-analytics",
        "consent": "on",
    }


GOOD_REPLY = {
    "match_score": 60,
    "verdict": "Partial Match",
    "matched_skills": ["Excel", "SQL"],
    "missing_skills": ["Power BI"],
    "strengths": ["Clear project work"],
    "improvement_suggestions": ["Build one Power BI dashboard"],
    "summary": "A fair start for this track.",
}


class FakeGemini:
    """Stands in for genai.Client. Set `replies` to texts or exceptions."""

    def __init__(self):
        self.replies = [json.dumps(GOOD_REPLY)]
        self.calls = []
        self.waits = []
        self.models = self

    def __call__(self, **kwargs):
        self.client_args = kwargs
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        # The last reply repeats, so a test can send several submissions.
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply)


@pytest.fixture(autouse=True)
def gemini(monkeypatch):
    """Every test uses a fake Gemini, a fake key and an empty submission history."""
    fake = FakeGemini()
    monkeypatch.setattr(app_module.genai, "Client", fake)
    monkeypatch.setattr(app_module.time, "sleep", fake.waits.append)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    app_module.recent_emails.clear()
    app_module.recent_ips.clear()
    return fake


class FakeGmail:
    """Stands in for smtplib.SMTP_SSL, so no test can send a real email."""

    def __init__(self):
        self.sent = []
        self.logins = []
        self.connections = []
        self.connect_error = self.login_error = self.send_error = None

    def __call__(self, *args, **kwargs):
        self.connections.append((args, kwargs))
        if self.connect_error:
            raise self.connect_error
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def login(self, user, password):
        self.logins.append((user, password))
        if self.login_error:
            raise self.login_error

    def send_message(self, msg):
        if self.send_error:
            raise self.send_error
        self.sent.append(msg)


@pytest.fixture(autouse=True)
def gmail(monkeypatch):
    fake = FakeGmail()
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", fake)
    monkeypatch.setenv("GMAIL_USER", "project@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
    return fake


class FakeSheet:
    """Stands in for requests.post, so no test can touch a real Google Sheet."""

    def __init__(self):
        self.rows = [list(storage.COLUMNS)]
        self.calls = []
        self.list_error = self.append_error = None  # an exception, or a reply to return

    def __call__(self, url, json, timeout):
        self.calls.append({"url": url, "timeout": timeout, **json})
        error = self.list_error if json["action"] == "list" else self.append_error
        if isinstance(error, Exception):
            raise error
        if error is not None:
            return error
        if json["action"] == "list":
            return sheet_reply({"ok": True, "rows": [list(row) for row in self.rows]})
        self.rows.append(list(json["row"]))
        return sheet_reply({"ok": True})


def sheet_reply(data, status=200):
    reply = storage.requests.Response()
    reply.status_code = status
    reply.url = "https://sheet.example.com/private-id"
    reply._content = (data if isinstance(data, str) else json.dumps(data)).encode()
    return reply


@pytest.fixture(autouse=True)
def sheet(monkeypatch):
    fake = FakeSheet()
    monkeypatch.setattr(storage.requests, "post", fake)
    monkeypatch.setenv("SHEET_WEBHOOK_URL", "https://sheet.example.com/private-id")
    monkeypatch.setenv("SHEET_SECRET", "fake-sheet-secret")
    monkeypatch.setenv("ADMIN_KEY", "fake-admin-key")
    return fake
