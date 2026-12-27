import sys
from pathlib import Path

from openpyxl import load_workbook

import app as app_module
import storage

ROOT = Path(app_module.__file__).parent
sys.path.insert(0, str(ROOT / "samples"))

import make_samples  # noqa: E402


def test_sample_workbook_matches_the_resumes_and_the_app():
    book = load_workbook(ROOT / "sample_applicants.xlsx")
    assert book.sheetnames == ["Submissions", "Summary"]
    heading, *rows = [list(row) for row in book["Submissions"].values]
    assert heading == storage.COLUMNS
    assert rows == [make_samples.make_row(sample) for sample in make_samples.SAMPLES]
    assert [row[9] for row in rows] == storage.VERDICTS


def test_samples_are_labelled_as_test_data():
    for sample in make_samples.SAMPLES:
        text, _ = app_module.extract_text((ROOT / "samples" / sample["file"]).read_bytes())
        assert make_samples.LABEL in text
        assert sample["name"].startswith("TEST DATA")
        assert sample["email"].endswith("@example.com")
        assert sample["phone"].startswith("0000000")
