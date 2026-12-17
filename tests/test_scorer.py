import pytest

from config import SCORE_WEIGHTS
from seo import scorer
from seo.scorer import score_metadata

GOOD_TITLE = "Python Tutorial for Beginners 2026: Complete Course"
GOOD_DESC = (
    "Python tutorial for beginners: learn Python step by step in this complete "
    "course. What will you build first? Tell me in the comments!\n\n"
    "Chapters:\n0:00 Intro\n1:30 Install Python\n6:00 Variables\n12:00 Loops\n\n"
    "Subscribe and like if this helped. Code: https://example.com/code\n"
    + "This course covers variables, loops, functions and small projects. " * 3
    + "\n#Python #Tutorial #2026"
)
GOOD_TAGS = [
    "python tutorial", "python for beginners", "learn python", "python course",
    "python 2026", "python basics", "python projects", "python loops",
    "python functions", "python install", "python for kids",
    "programming tutorial", "coding for beginners", "python step by step",
    "complete python course",
]


def run(title, desc, tags, **kw):
    return score_metadata(title, desc, tags, primary_keyword="python tutorial", **kw)


def test_weights_add_up_to_one():
    assert sum(SCORE_WEIGHTS.values()) == pytest.approx(1.0)


def test_well_optimised_beats_weak_beats_empty():
    good = run(GOOD_TITLE, GOOD_DESC, GOOD_TAGS, has_chapters=True)
    weak = run("my video", "check it out", ["video"])
    empty = run("", "", [])
    assert good["total_score"] > weak["total_score"] > empty["total_score"]
    assert good["grade"] in {"A+", "A", "B"}
    assert empty["grade"] == "F"


def test_empty_input_does_not_crash_and_stays_in_range():
    r = score_metadata("", "", [])
    assert 0 <= r["total_score"] <= 100
    assert set(r["breakdown"]) == set(SCORE_WEIGHTS)


def test_missing_keyword_in_title_is_flagged():
    r = score_metadata("Cooking pasta at home today", "", [], primary_keyword="python tutorial")
    assert any("not found in title" in s for s in r["suggestions"])


def test_keyword_in_title_scores_higher_than_without():
    with_kw = scorer._score_title("Python Tutorial for Beginners 2026", "python tutorial", [])
    without = scorer._score_title("Cooking for Beginners 2026", "python tutorial", [])
    assert with_kw["score"] > without["score"]


def test_keyword_stuffing_is_flagged():
    stuffed = "python tutorial " * 40
    r = scorer._score_description(stuffed, "python tutorial", [], has_chapters=False)
    assert any("stuffing" in s.lower() for s in r["suggestions"])


def test_no_thumbnail_scores_low_and_says_so():
    r = scorer._score_thumbnail(None)
    assert r["score"] == 20
    assert "No custom thumbnail" in r["suggestions"][0]


def test_thumbnail_path_that_does_not_exist_is_reported(tmp_path):
    r = scorer._score_thumbnail(str(tmp_path / "nope.jpg"))
    assert r["score"] == 10
    assert "not found" in r["suggestions"][0]


@pytest.mark.parametrize(
    "factor_score,grade",
    [(100, "A+"), (90, "A+"), (89, "A"), (80, "A"), (79, "B"), (70, "B"),
     (69, "C"), (60, "C"), (59, "D"), (50, "D"), (49, "F"), (0, "F")],
)
def test_grade_boundaries(monkeypatch, factor_score, grade):
    fixed = {"score": factor_score, "suggestions": []}
    for name in ("_score_title", "_score_description", "_score_tags",
                 "_score_thumbnail", "_score_engagement", "_score_freshness"):
        monkeypatch.setattr(scorer, name, lambda *a, **k: fixed)
    r = score_metadata("t", "d", [])
    assert r["total_score"] == factor_score
    assert r["grade"] == grade
