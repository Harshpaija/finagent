import pytest

from app.agents.verification_agent import compute_confidence, extract_numbers, number_supported, numeric_check, recheck_calculations, verify

EVIDENCE = [{"document": "report.pdf", "page": 42, "content": "Revenue was 21,400 million in FY2025 and 18,200 million in FY2024.", "score": 0.9, "document_id": "d"}]
CALC = {"label": "Growth", "operation": "percentage_change", "inputs": {"old": 18200, "new": 21400}, "result": 17.582417582417584, "verified_inputs": True}


def test_extract_numbers_ignores_years_citations_sources():
    nums = extract_numbers("In FY2025 revenue hit $21,400 million [report, p.42], up 17.6%.\n**Sources**\n1. report.pdf — Page 42")
    assert nums == [21400.0, 17.6]


def test_scaled_numbers_are_matched():
    assert number_supported(21.4, [21400.0], [])  # billions vs millions
    assert not number_supported(99.9, [21400.0], [])
    assert number_supported(17.6, [], [17.582])


def test_numeric_check_flags_invented_figures():
    score, bad = numeric_check("Revenue was $21,400 million, up 17.6%, with 55% margin.", EVIDENCE, [CALC])
    assert bad == ["55"] and score == pytest.approx(2 / 3)


def test_recheck_detects_tampered_result_and_ungrounded_inputs():
    assert recheck_calculations([CALC]) == []
    assert recheck_calculations([{**CALC, "result": 25.0}])
    assert recheck_calculations([{**CALC, "verified_inputs": False}])


def test_confidence_uses_only_available_signals():
    assert compute_confidence({"a": 1.0, "b": 0.5, "c": None}) == 0.75
    assert compute_confidence({"a": None}) == 0.0


async def test_verify_passes_grounded_answer(fake_llm):
    r = await verify("Revenue was $21,400 million in FY2025 [report, p.42].", EVIDENCE, [], [])
    assert r["recommendation"] == "PASS" and r["confidence"] > 0.5 and not r["citation_errors"]


async def test_verify_fails_bad_citation(fake_llm):
    r = await verify("Revenue was $21,400 million [report, p.99].", EVIDENCE, [], [])
    assert r["recommendation"] == "FAIL" and r["citation_errors"]


async def test_verify_fails_unsupported_claim(fake_llm):
    fake_llm.responses["strict fact-checker"] = '{"claims":[{"claim":"Margins doubled","supported":false,"citation_ok":true}]}'
    r = await verify("Revenue was $21,400 million [report, p.42]. Margins doubled [report, p.42].", EVIDENCE, [], [])
    assert r["recommendation"] == "FAIL" and r["unsupported_claims"] == ["Margins doubled"]


async def test_verify_abstention_passes(fake_llm):
    r = await verify("I don't have sufficient evidence in the uploaded documents to answer this.", [], [], [])
    assert r["recommendation"] == "PASS" and r.get("abstained")
