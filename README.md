# AI Resume & JD Match Analyzer

A learning project. A candidate picks an internship track and uploads a PDF resume. Google Gemini
compares the resume with that track's job description, and the app shows the result, emails it and
saves it to a Google Sheet.

**This is a learning and screening tool. It does not promise a job or internship.** Use made-up
sample resumes only: on Gemini's free tier, Google may use what you submit to improve its products.

**Live app:** https://resume-analyzer-sigma-two.vercel.app/

## Features

- Phone-friendly form with two tracks: Data Analytics with AI Full Stack, and Forward Deployed
  Engineer (FDE)
- PDF type and 4 MB size checks in the browser and on the server
- Reads up to 5 pages, with clear messages for scanned, blank, damaged and password-protected PDFs
- A fixed skill checklist for each track. A skill counts as matched only if the resume text shows it
- Score meter, verdict badge, skill chips, strengths and improvement tips
- Result email, and one Google Sheet row for each successful analysis
- Admin page that downloads `applicants.xlsx`, with a Summary sheet that uses formulas
- A limit on repeat submissions

## Screenshots

Grey boxes hide personal details.

**Strong Match result**

<img src="screenshots/01-result-strong.png" alt="Result page showing a score of 90 out of 100, a green Strong Match badge and 14 matched skills" width="480">

**Partial Match result**

<img src="screenshots/02-result-partial.png" alt="Result page showing a score of 74 out of 100, an orange Partial Match badge, and Excel as the missing required skill" width="480">

**Needs Upskilling result**

<img src="screenshots/03-result-needs-upskilling.png" alt="Result page showing a score of 10 out of 100, a red Needs Upskilling badge and the required skills not found" width="480">

**Result on a phone**

<img src="screenshots/06-phone-result.png" alt="Phone view of a result with a score of 64 out of 100 and an orange Partial Match badge" width="300">

**Result email**

<img src="screenshots/08-result-email.png" alt="Email with the track, a score of 62 out of 100, matched and missing skills, and next steps; the name is hidden" width="300">

**Downloaded Excel file, Submissions sheet**

<img src="screenshots/10-excel-submissions.png" alt="Excel Submissions sheet with column headings and one test row; the email and phone are hidden" width="800">

**Downloaded Excel file, Summary sheet**

<img src="screenshots/11-excel-summary.png" alt="Excel Summary sheet with total submissions, average match score, and counts for each verdict and track" width="480">

### More screenshots

**Form on a phone**

<img src="screenshots/04-phone-form.png" alt="Phone view of the top of the form, with full name, email and phone fields" width="300">

**Notices and consent on a phone**

<img src="screenshots/05-phone-consent.png" alt="Phone view of the notices before upload, the PDF picker, the consent boxes and the Analyze button" width="300">

**Skill chips on a phone**

<img src="screenshots/07-phone-skills.png" alt="Phone view of matched skills, missing required skills, missing good-to-have skills and strengths" width="300">

**Saved rows in the Google Sheet**

<img src="screenshots/09-google-sheet.png" alt="Google Sheet with eight saved rows; personal details are hidden" width="800">

**Admin page with a wrong key**

<img src="screenshots/12-admin-wrong-key.png" alt="Admin download page showing the message: That admin key is not correct" width="480">

**Message for a scanned PDF**

<img src="screenshots/13-scanned-pdf-message.png" alt="Form showing a message that a scanned or image PDF cannot be read" width="480">

**Message for a repeat submission**

<img src="screenshots/14-repeat-limit.png" alt="Form showing a message that this email was used a moment ago and to try again in about 113 seconds" width="480">

## How it works

```
Form + PDF (browser) -> FastAPI backend -> PDF text -> Gemini -> checks on the server
                                                                   |-> Gmail result email
                                                                   |-> Google Sheet row
Admin page -> FastAPI backend -> Google Sheet -> applicants.xlsx
```

| File | What it does |
|---|---|
| `app.py` | Routes, validation, PDF reading, job descriptions, Gemini, scoring, repeat limits |
| `mailer.py` | Builds and sends the result email |
| `storage.py` | Saves and reads Sheet rows, builds the Excel file |
| `public/` | The candidate page and the admin page |
| `samples/` | Three made-up resumes, and the script that builds them and the sample workbook |
| `sample_applicants.xlsx` | Three rows, all labelled as test data |
| `screenshots/` | Images used in this README |
| `tests/` | Automated tests |

**Scoring.** The four required headings in the job description share 90 points, and the
good-to-have skills share 10. Gemini can lower that total by up to 15 points for weak evidence, but
cannot raise it. The server then sets the verdict: 75-100 Strong Match, 45-74 Partial Match, 0-44
Needs Upskilling. The server also writes the summary from the final skill lists, so the two cannot
disagree.

**Safety.** Resume text is sent to Gemini as data, separate from the instructions. The form's name,
email and phone are not sent, but contact details written inside a resume are. Logs record only
error types, never personal details or keys.

## Run it on your computer (Windows)

You need Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
```

Fill in `.env`, then start the app and open http://127.0.0.1:8000:

```powershell
.venv\Scripts\python -m uvicorn app:app --reload
```

## Environment variables

Set these in `.env` on your computer and in the Vercel project settings. Never commit real values.

| Name | What it is |
|---|---|
| `GEMINI_API_KEY` | Gemini API key |
| `GEMINI_MODEL` | Gemini model name, `gemini-3.5-flash-lite` |
| `GMAIL_USER` | Gmail address that sends the results |
| `GMAIL_APP_PASSWORD` | Google App Password for that account, not its normal password |
| `SHEET_WEBHOOK_URL` | Apps Script web app URL |
| `SHEET_SECRET` | Long random text, the same as in Apps Script |
| `ADMIN_KEY` | Long random text for the admin download |
| `RATE_LIMIT_SECONDS` | Optional. Wait before the same email can submit again. Default 300 |

To create the App Password, turn on 2-Step Verification for the Gmail account, then open
https://myaccount.google.com/apppasswords.

## Set up the Google Sheet

1. Create a Google Sheet, name its tab `Submissions`, and put these 15 headings in row 1, in this
   order:

   `timestamp`, `full_name`, `email`, `phone`, `passout_year`, `target_track`, `wants_internship`,
   `consent_given`, `match_score`, `verdict`, `matched_skills`, `missing_skills`, `ai_summary`,
   `resume_file`, `email_sent`

2. In the Sheet, open **Extensions > Apps Script**, paste this code and save:

   ```javascript
   function doPost(e) {
     const body = JSON.parse(e.postData.contents);
     const secret = PropertiesService.getScriptProperties().getProperty('SHEET_SECRET');
     if (!secret || body.secret !== secret) return reply({ok: false});

     const sheet = SpreadsheetApp.getActive().getSheetByName('Submissions');
     if (body.action === 'list')
       return reply({ok: true, rows: sheet.getDataRange().getValues()});

     // the leading ' keeps text as text and blocks formula injection
     sheet.appendRow(body.row.map(v => typeof v === 'string' ? "'" + v : v));
     return reply({ok: true});
   }

   function reply(obj) {
     return ContentService.createTextOutput(JSON.stringify(obj))
       .setMimeType(ContentService.MimeType.JSON);
   }
   ```

3. Open **Project Settings > Script Properties** and add `SHEET_SECRET`, with the same long random
   text as in `.env`.
4. Choose **Deploy > New deployment > Web app**. Set *Execute as* to **Me** and *Who has access* to
   **Anyone**. Copy the web app URL into `SHEET_WEBHOOK_URL`.
5. Keep the Sheet itself private. If you change the code later, deploy it again as a new version.

Never put the real URL or secret in this file or anywhere else on GitHub.

## Download the Excel file

Open `/admin.html`, type the `ADMIN_KEY` and select **Download Excel**. The key is sent only in the
`X-Admin-Key` header and is never stored. Excel works out the Summary formulas when it opens the
file, so a preview may show them empty.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

The tests use stand-ins for Gemini, Gmail and the Google Sheet. They need no keys, never read
`.env`, and send nothing.

To build the sample resumes and workbook again, run `.venv\Scripts\python samples\make_samples.py`.
They pass through the app's own checklist rules, with a hand-written reply in place of Gemini, so a
live score can differ. `.venv\Scripts\python tests\make_pdfs.py` writes difficult PDFs to
`test_pdfs/` for manual testing.

## Deploy on Vercel

1. Push the project to GitHub. Check first that `.env` is not in the list from `git status`.
2. Open https://vercel.com/new and import the repository. Keep the build settings as they are.
3. Add each environment variable from the table above.
4. Select **Deploy**, then open the link and test the form, the email, the Sheet row and the admin
   download.

After changing a variable, redeploy. After changing code, `git push` deploys it.

### Why `public/` is mounted only on your computer

The course guide mounts `public/` in `app.py`. Vercel's FastAPI documentation says not to do that,
because Vercel serves the folder itself. So `app.py` mounts it only when it is not running on
Vercel, and the same code works in both places.

## Delete a person's data

People can ask for deletion at the email address in the page footer. When someone asks:

1. In the Google Sheet, find every row with their email address and delete those rows. Older copies
   can remain in the Sheet's version history.
2. In the project Gmail account, delete the result emails sent to them from Sent, along with any
   bounce messages, then empty the Bin.
3. Delete any downloaded `applicants.xlsx` files that include them.
4. Reply to confirm what was deleted.

The app keeps the resume's file name and results, not the PDF itself. Text already sent to Gemini
cannot be recalled from this app, which is why the form asks for made-up resumes only.

## Known limits

- Scanned resumes are not read, because the app has no text recognition (OCR).
- Only the first 5 pages, and at most 30,000 characters, are analysed.
- Skills are found by matching words and common alternatives, so unusual wording can be missed.
- Gemini's answers can vary a little between runs.
- `email_sent` means Gmail accepted the message. A wrong address can still bounce later.
- The limit for each network is kept in memory, so on Vercel each running copy counts separately.
  The limit for each email address is also checked against the Sheet.
- Every submission reads the whole Sheet for that check, so it will slow down as the Sheet grows.
  After 5 seconds the app skips the check.
- Gemini's free tier and personal Gmail accounts have usage limits.
