# AI Resume & JD Match Analyzer

A learning project: a candidate uploads a PDF resume, Google Gemini compares it with an internship
job description, and the app shows, emails and saves the result. It does not promise a job or
internship.

Use made-up sample resumes only. On Gemini's free tier, Google may use what you submit to improve
its products.

## Run it on your computer (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
.venv\Scripts\python -m uvicorn app:app --reload
```

Fill in `.env` before the last command, then open http://127.0.0.1:8000. Run the tests with
`.venv\Scripts\python -m pytest`. They use fakes, so they need no keys and send nothing.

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
   **Anyone**. Copy the web app URL into `SHEET_WEBHOOK_URL` in `.env`.
5. Keep the Sheet itself private. If you change the code later, deploy it again as a new version.

Never put the real URL or secret in this file or anywhere else on GitHub.

## Download the Excel file

Open `/admin.html`, type the `ADMIN_KEY` from `.env` and select **Download Excel**. The key is sent
only in the `X-Admin-Key` header and is never stored. The file has a **Submissions** sheet and a
**Summary** sheet with formulas for the total, the average score, and the counts by verdict and
track. Excel works the formulas out when it opens the file, so a preview may show them empty.
