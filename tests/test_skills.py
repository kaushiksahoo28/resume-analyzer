import json

import make_pdfs
import pytest
from conftest import GOOD_REPLY

import app as app_module

NO_EXCEL = "\n".join(make_pdfs.NO_EXCEL_LINES)
SCHEMA_FIELDS = ["match_score", "verdict", "matched_skills", "missing_skills", "strengths",
                 "improvement_suggestions", "summary"]


def required(track):
    return [item for group in app_module.TRACKS[track]["required"].values() for item in group]


def checklist(track):
    return required(track) + app_module.TRACKS[track]["good_to_have"]


def run(gemini, text, track, **changes):
    gemini.replies = [json.dumps({**GOOD_REPLY, **changes})]
    return app_module.analyze_resume(text, track)


def has(item, text):
    return bool(app_module.SKILL_EVIDENCE[item].search(text))


# --- The two results that were reported as wrong ------------------------------------

def test_reported_data_analytics_case(gemini):
    result = run(
        gemini, NO_EXCEL, "data-analytics", match_score=90,
        matched_skills=["Python", "Pandas", "NumPy", "SQL", "Power BI", "DAX", "Gemini API",
                        "Prompt engineering", "HTML", "CSS", "JavaScript", "GitHub"],
        missing_skills=["FastAPI/Flask"],
        strengths=["Covers all core competencies", "Built a Power BI sales dashboard"],
        summary="The candidate covers all core competencies.")
    assert "Excel" in result["missing_skills"]
    assert "Kaggle/GitHub" in result["missing_skills"]
    assert "all core" not in result["summary"]
    assert "Required skills not found: Excel." in result["summary"]
    assert result["strengths"] == ["Built a Power BI sales dashboard"]
    assert result["match_score"] <= 75


def test_reported_fde_case(gemini):
    result = run(
        gemini, NO_EXCEL, "fde", match_score=85,
        matched_skills=["Python", "Django", "MySQL", "REST APIs", "JSON", "Git", "LLM APIs"],
        missing_skills=["FastAPI", "Flask"])
    assert "Excel automation" in result["missing_skills"]
    assert result["missing_skills"].count("FastAPI/Flask") == 1
    shown = result["matched_skills"] + result["missing_skills"]
    assert not {"Django", "MySQL", "FastAPI", "Flask"} & set(shown)
    assert "SQL" in result["matched_skills"]
    assert result["match_score"] < 75


# --- Checklist rules -------------------------------------------------------------------

@pytest.mark.parametrize("track", ["data-analytics", "fde"])
@pytest.mark.parametrize("matched,missing", [
    ([], []),
    (["Rust", "Excel", "Python"], ["Cobol"]),
    (["Python"], ["Python"]),
    (["python", "PYTHON", "MySQL", "SQL"], ["sql"]),
])
def test_every_item_is_in_exactly_one_list(gemini, track, matched, missing):
    result = run(gemini, NO_EXCEL, track, matched_skills=matched, missing_skills=missing)
    shown = result["matched_skills"] + result["missing_skills"]
    assert sorted(shown) == sorted(checklist(track))
    assert list(result) == SCHEMA_FIELDS


def test_match_without_evidence_moves_to_missing(gemini):
    result = run(gemini, "Python and SQL projects", "data-analytics",
                 matched_skills=checklist("data-analytics"), missing_skills=[])
    assert result["matched_skills"] == ["SQL", "Python"]


def test_gemini_can_rule_out_a_skill_that_is_only_wished_for(gemini):
    result = run(gemini, "Python. I want to learn Power BI.", "data-analytics",
                 matched_skills=["Python"], missing_skills=["Power BI"])
    assert "Power BI" in result["missing_skills"]


@pytest.mark.parametrize("framework", ["FastAPI", "Flask", "Fast API"])
def test_either_framework_is_enough(gemini, framework):
    result = run(gemini, f"Python, {framework}", "fde", matched_skills=[framework], missing_skills=[])
    assert "FastAPI/Flask" in result["matched_skills"]


def test_every_checklist_item_has_an_evidence_rule():
    for track in app_module.TRACKS:
        assert set(checklist(track)) <= set(app_module.SKILL_EVIDENCE)
        assert len(set(checklist(track))) == len(checklist(track))


# --- Evidence rules -----------------------------------------------------------------------

@pytest.mark.parametrize("item,text", [
    ("JavaScript", "HTML, CSS, JS"), ("JavaScript", "Node.js"), ("JavaScript", "React, Redux"),
    ("SQL", "MySQL"), ("SQL", "PostgreSQL"), ("SQL", "SQL Server"),
    ("Cloud deployment", "hosted on AWS"), ("Cloud deployment", "deployed to the cloud"),
    ("Excel", "Advanced Excel"), ("Excel", "MS excel, word"), ("Power BI", "PowerBI"),
    ("Python", "Python3"), ("Git", "Git, GitHub"), ("Kaggle/GitHub", "github.com/test"),
    ("Kaggle/GitHub", "Kaggle notebooks"), ("Excel automation", "openpyxl"),
    ("Excel automation", "automated monthly Excel reports"), ("REST APIs", "RESTful services"),
    ("Environment secrets", "keys kept in .env"), ("Data pipelines", "ETL jobs"),
    ("Prompt engineering", "wrote prompts"), ("LLM APIs", "OpenAI API"),
    ("AI evaluation", "evaluated the model outputs"), ("AI evaluation", "LLM evaluation"),
])
def test_sensible_aliases_count(item, text):
    assert has(item, text)


@pytest.mark.parametrize("item,text", [
    ("Kaggle/GitHub", "Git"), ("Git", "GitHub"), ("Git", "digital"),
    ("JavaScript", "Java"), ("JavaScript", "Java, Python scripting"), ("JavaScript", "react quickly"),
    ("FastAPI/Flask", "Django REST framework"), ("SQL", "NoSQL"), ("SQL", "No-SQL, MongoDB"),
    ("Excel", "I excel at teamwork"), ("Excel", "driven to excel"), ("Excel", "Google Sheets"),
    ("Excel automation", "Excel"), ("Excel automation", "Automation testing. Excel basics."),
    ("REST APIs", "the rest of the team"), ("Prompt engineering", "prompt delivery"),
    ("LLM APIs", "used ChatGPT"), ("Data pipelines", "CI/CD pipeline"),
])
def test_lookalikes_do_not_count(item, text):
    assert not has(item, text)


# --- Score and summary ------------------------------------------------------------------------

@pytest.mark.parametrize("track", ["data-analytics", "fde"])
def test_missing_required_costs_more_than_good_to_have(track):
    everything = set(checklist(track))
    assert app_module.checklist_score(track, everything) == 100
    assert app_module.checklist_score(track, set()) == 0
    extras = app_module.TRACKS[track]["good_to_have"]
    dearest_extra = max(100 - app_module.checklist_score(track, everything - {e}) for e in extras)
    for item in required(track):
        assert 100 - app_module.checklist_score(track, everything - {item}) > dearest_extra
    # Every good-to-have skill together cannot make up for the required ones.
    assert app_module.checklist_score(track, set(extras)) == 10


@pytest.mark.parametrize("said,expected", [(100, 75), (70, 70), (0, 60)])
def test_gemini_score_is_kept_within_limits(gemini, monkeypatch, said, expected):
    monkeypatch.setattr(app_module, "checklist_score", lambda track, matched: 75)
    assert run(gemini, NO_EXCEL, "fde", match_score=said)["match_score"] == expected


def test_strength_that_praises_a_missing_skill_is_removed(gemini):
    result = run(gemini, NO_EXCEL, "data-analytics",
                 strengths=["Advanced Excel modelling", "Solid Python projects"])
    assert result["strengths"] == ["Solid Python projects"]
    assert "Excel modelling" not in result["summary"]


def test_summary_when_nothing_is_missing(gemini):
    text = "Excel, SQL, Power BI, DAX, Python, Pandas, NumPy, prompt engineering, Gemini API"
    result = run(gemini, text, "data-analytics", match_score=95, matched_skills=[], missing_skills=[])
    assert "9 of the 9 required skills" in result["summary"]
    assert "No required skill is missing" in result["summary"]
    assert result["match_score"] == 90


def test_missing_required_skill_always_gets_a_tip(gemini):
    tips = ["Sharpen DAX", "Try FastAPI"]
    result = run(gemini, NO_EXCEL, "data-analytics", matched_skills=[], missing_skills=[],
                 improvement_suggestions=tips)
    first, *rest = result["improvement_suggestions"]
    assert first.endswith("in a project: Excel.")
    assert rest == tips


def test_no_extra_tip_when_gemini_already_covers_the_gap(gemini):
    tips = ["Practise Excel pivot tables"]
    result = run(gemini, NO_EXCEL, "data-analytics", matched_skills=[], missing_skills=[],
                 improvement_suggestions=tips)
    assert result["improvement_suggestions"] == tips
