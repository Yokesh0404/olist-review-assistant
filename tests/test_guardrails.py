"""Step 8: tests for the free guardrails (no API, no database)."""
from src.guardrails import check_input, check_citations

ID_A = "a" * 32
ID_B = "b" * 32
ID_FAKE = "f" * 32
REVIEWS = [{"review_id": ID_A}, {"review_id": ID_B}]


def test_short_question_rejected():
    assert check_input("hi") is not None


def test_empty_question_rejected():
    assert check_input("   ") is not None
    assert check_input(None) is not None


def test_long_question_rejected():
    assert check_input("x" * 301) is not None


def test_normal_question_accepted():
    assert check_input("Why are deliveries late?") is None


def test_valid_citations():
    cited, invalid = check_citations(f"- Late [{ID_A}]\n- Broken [{ID_B}]", REVIEWS)
    assert cited == [ID_A, ID_B]
    assert invalid == []


def test_invented_citation_caught():
    cited, invalid = check_citations(f"- Late [{ID_A}]\n- Made up [{ID_FAKE}]", REVIEWS)
    assert invalid == [ID_FAKE]


def test_duplicate_citations_counted_once():
    cited, _ = check_citations(f"[{ID_A}] and again [{ID_A}]", REVIEWS)
    assert cited == [ID_A]


def test_no_citations():
    cited, invalid = check_citations("An answer with no sources", REVIEWS)
    assert cited == [] and invalid == []