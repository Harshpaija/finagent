import pytest

from app.tools.calculator import calculator
from app.tools.financial_tools import average, cagr, difference, margin, parse_money, percentage_change, ratio, run_operation, total


def test_percentage_change_matches_spec_example():
    assert percentage_change(10, 14).value == pytest.approx(40.0)


def test_percentage_change_decline_and_zero_base():
    assert percentage_change(200, 150).value == pytest.approx(-25.0)
    with pytest.raises(ValueError):
        percentage_change(0, 5)


def test_cagr():
    assert cagr(100, 121, 2).value == pytest.approx(10.0)
    with pytest.raises(ValueError):
        cagr(100, 121, 0)
    with pytest.raises(ValueError):
        cagr(-5, 10, 2)


def test_basic_ops():
    assert difference(10.2, 13.4).value == pytest.approx(3.2)
    assert average([2, 4, 6]).value == 4
    assert total([1.5, 2.5]).value == 4
    assert ratio(3, 4).value == 0.75
    assert margin(25, 200).value == 12.5
    with pytest.raises(ValueError):
        ratio(1, 0)
    with pytest.raises(ValueError):
        average([])


@pytest.mark.parametrize(
    "text,expected",
    [("$21.4 billion", 21.4e9), ("(1,234)", -1234), ("12.5%", 12.5), ("€3 million", 3e6), ("1,000", 1000)],
)
def test_parse_money(text, expected):
    assert parse_money(text) == pytest.approx(expected)


def test_parse_money_rejects_garbage():
    with pytest.raises(ValueError):
        parse_money("abc")


def test_safe_calculator_blocks_code_execution():
    assert calculator("(14 - 10) / 10 * 100") == pytest.approx(40)
    assert calculator("2 ^ 3") == 8
    for bad in ("__import__('os').system('echo hi')", "open('x')", "1 + a", "2 ** 10000"):
        with pytest.raises(ValueError):
            calculator(bad)


def test_run_operation_dispatch_and_errors():
    r = run_operation("percentage_change", {"old": 10, "new": 14}, "Rev")
    assert r.value == pytest.approx(40) and r.unit == "%"
    with pytest.raises(ValueError):
        run_operation("percentage_change", {"old": 10})
    with pytest.raises(ValueError):
        run_operation("nope", {})
