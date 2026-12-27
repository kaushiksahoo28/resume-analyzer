"""AI Resume & JD Match Analyzer: FastAPI backend."""
import io
import os
import re
from pathlib import Path

import pdfplumber
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pdfminer.pdfdocument import PDFPasswordIncorrect

load_dotenv()

PUBLIC_DIR = Path(__file__).parent / "public"
MAX_PDF_BYTES = 4 * 1024 * 1024
MAX_PDF_PAGES = 5
MIN_TEXT_CHARS = 50  # fewer means a scan or a blank page, even with a footer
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


def extract_text(data):
    """Return (text, truncated) from the first pages of a PDF."""
    try:
        # Ask for one page more than we read, to know if the file was longer.
        wanted = list(range(1, MAX_PDF_PAGES + 2))
        with pdfplumber.open(io.BytesIO(data), pages=wanted, raise_unicode_errors=False) as pdf:
            if not pdf.pages:
                raise ValueError("no pages")
            truncated = len(pdf.pages) > MAX_PDF_PAGES
            pages = pdf.pages[:MAX_PDF_PAGES]
            text = "\n".join(page.extract_text() or "" for page in pages)
            has_images = any(page.images for page in pages)
    except Exception as err:  # the PDF libraries raise many types for bad files
        # pdfplumber wraps the original error, so look inside it too.
        if any(isinstance(e, PDFPasswordIncorrect) for e in (err, *err.args)):
            raise UserError("This PDF is password-protected. Please remove the password and "
                            "upload it again.", "resume") from None
        raise UserError("We could not open this PDF. It may be damaged. Please export it "
                        "again and retry.", "resume") from None

    # "(cid:12)" is what the library returns for letters it cannot decode.
    text = re.sub(r"\(cid:\d+\)", "", text).replace("\x00", "").strip()
    if len("".join(text.split())) < MIN_TEXT_CHARS:
        if has_images:
            raise UserError("This looks like a scanned or image PDF, so we cannot read its text. "
                            "Please upload a text-based PDF, such as one exported from Word or "
                            "Google Docs.", "resume")
        raise UserError("We could not find readable text in this PDF. It may be blank. Please "
                        "upload a text-based PDF resume.", "resume")
    return text, truncated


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
    text, truncated = extract_text(read_upload(resume))
    message = f"Resume read: {len(text)} characters found. AI analysis is added in the next step."
    if truncated:
        message += f" Your PDF is long, so only the first {MAX_PDF_PAGES} pages were read."
    return {"message": message}


# Local development only. Vercel serves public/ from its CDN and its docs say
# not to mount that folder. Keep this after all routes.
if not os.environ.get("VERCEL") and PUBLIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")
