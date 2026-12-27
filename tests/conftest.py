import os
import sys
from pathlib import Path

import dotenv
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Tests must never read the real .env or use real keys.
dotenv.load_dotenv = lambda *args, **kwargs: False
for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "GMAIL_USER", "GMAIL_APP_PASSWORD",
             "SHEET_WEBHOOK_URL", "SHEET_SECRET", "ADMIN_KEY", "RATE_LIMIT_SECONDS", "VERCEL"):
    os.environ.pop(name, None)

from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402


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
