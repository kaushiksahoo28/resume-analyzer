"""AI Resume & JD Match Analyzer: FastAPI backend."""
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

PUBLIC_DIR = Path(__file__).parent / "public"
MAX_PDF_BYTES = 4 * 1024 * 1024
PASSOUT_YEARS = {"2025", "2026", "2027", "0"}  # 0 means Other
TRACKS = {
    "data-analytics": "Data Analytics with AI Full Stack Intern",
    "fde": "Forward Deployed Engineer (FDE) Intern",
}
# Deliberately strict: one plain address only, so a comma or line break
# can never turn the result email into a message to several people.
EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")

app = FastAPI(title="AI Resume & JD Match Analyzer")


class UserError(Exception):
    """A problem the candidate can fix. The message is shown to them."""

    def __init__(self, message, field=None, status=422):
        super().__init__(message)
        self.message, self.field, self.status = message, field, status


@app.exception_handler(UserError)
def handle_user_error(_request: Request, err: UserError):
    return JSONResponse({"error": err.message, "field": err.field}, status_code=err.status)


@app.exception_handler(RequestValidationError)
def handle_bad_request(_request: Request, _err: RequestValidationError):
    return JSONResponse(
        {"error": "Please check the form and try again.", "field": None}, status_code=422
    )


def is_ticked(value):
    return value.strip().lower() in {"on", "yes", "true"}


def validate_form(full_name, email, phone, passout_year, track, consent, intern):
    """Return clean applicant details, or raise UserError for the first problem."""
    full_name = " ".join(full_name.split())
    if not full_name or len(full_name) > 80 or not full_name.isprintable():
        raise UserError("Please enter your full name (up to 80 characters).", "full_name")

    email = email.strip().lower()
    if len(email) > 120 or not EMAIL_RE.fullmatch(email):
        raise UserError("Please enter a valid email address.", "email")

    phone = phone.strip()
    if not re.fullmatch(r"[0-9]{10}", phone):
        raise UserError("Please enter a 10-digit phone number.", "phone")

    if passout_year not in PASSOUT_YEARS:
        raise UserError("Please choose your pass-out year.", "passout_year")
    if track not in TRACKS:
        raise UserError("Please choose an internship track.", "track")
    if not is_ticked(consent):
        raise UserError("Please tick the consent box to continue.", "consent")

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "passout_year": int(passout_year),
        "track": track,
        "wants_internship": is_ticked(intern),
    }


def read_upload(resume):
    """Return the PDF bytes after checking its name, size and signature."""
    if resume is None or not resume.filename:
        raise UserError("Please choose your resume PDF.", "resume")
    if not resume.filename.lower().endswith(".pdf"):
        raise UserError("Please upload a PDF file.", "resume", 415)
    data = resume.file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise UserError("Your PDF is larger than 4 MB. Please upload a smaller file.", "resume", 413)
    if not data:
        raise UserError("This file is empty. Please choose another PDF.", "resume")
    # The browser-supplied type is easy to fake, so look at the file itself.
    if b"%PDF-" not in data[:1024]:
        raise UserError("This file is not a real PDF. Please upload a PDF file.", "resume", 415)
    return data


@app.post("/analyze")
def analyze(
    full_name: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    passout_year: str = Form(""),
    track: str = Form(""),
    consent: str = Form(""),
    intern: str = Form(""),
    resume: UploadFile | None = File(None),
):
    validate_form(full_name, email, phone, passout_year, track, consent, intern)
    read_upload(resume)
    return {"message": "All checks passed. Resume analysis is added in the next steps."}


# Local development only. Vercel serves public/ from its CDN and its docs say
# not to mount that folder. Keep this after all routes.
if not os.environ.get("VERCEL") and PUBLIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")
