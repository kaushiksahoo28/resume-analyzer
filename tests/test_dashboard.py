import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "public"
PAGE = (PUBLIC / "index.html").read_text(encoding="utf-8")
SCRIPT = (PUBLIC / "app.js").read_text(encoding="utf-8")


def test_text_is_never_inserted_as_html():
    for path in PUBLIC.glob("*.js"):
        code = path.read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(", code)


def test_every_id_used_by_the_script_exists():
    used = set(re.findall(r'(?:byId|getElementById|fillList)\("([\w-]+)"', SCRIPT))
    for name in re.findall(r'fillChips\("([\w-]+)"', SCRIPT):
        used |= {name, f"{name}-title"}
    assert len(used) > 12
    assert used <= set(re.findall(r'id="([\w-]+)"', PAGE))


def test_meter_is_described_for_screen_readers():
    meter = re.search(r'<div id="meter"[^>]*>', PAGE).group()
    for part in ('role="meter"', 'aria-label="Match score"', 'aria-valuemin="0"', 'aria-valuemax="100"'):
        assert part in meter
    assert "aria-valuetext" in SCRIPT and "aria-valuenow" in SCRIPT


def test_result_heading_can_take_focus():
    assert 'id="results-title" tabindex="-1"' in PAGE


def test_favicon_loads_on_both_pages(client):
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
    for page in ("/", "/admin.html"):
        assert 'href="favicon.svg"' in client.get(page).text
