"""Deterministic financial calculations. The LLM extracts numbers; these functions do the arithmetic."""
import re
from dataclasses import dataclass, field

from app.tools.calculator import calculator

__all__ = [
    "ToolResult",
    "percentage_change",
    "growth_rate",
    "cagr",
    "difference",
    "average",
    "total",
    "ratio",
    "margin",
    "parse_money",
    "run_operation",
    "OPERATIONS",
]


@dataclass
class ToolResult:
    label: str
    operation: str
    formula: str
    inputs: dict
    value: float
    unit: str = ""
    sources: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "operation": self.operation,
            "formula": self.formula,
            "inputs": self.inputs,
            "result": self.value,
            "unit": self.unit,
            "sources": self.sources,
        }


def percentage_change(old: float, new: float, label: str = "Percentage change") -> ToolResult:
    if old == 0:
        raise ValueError("Percentage change is undefined when the starting value is zero")
    v = (new - old) / abs(old) * 100
    return ToolResult(label, "percentage_change", f"(({new} - {old}) / |{old}|) × 100", {"old": old, "new": new}, v, "%")


def growth_rate(old: float, new: float, label: str = "Growth rate") -> ToolResult:
    r = percentage_change(old, new, label)
    r.operation = "growth_rate"
    return r


def cagr(start: float, end: float, periods: float, label: str = "CAGR") -> ToolResult:
    if periods <= 0:
        raise ValueError("CAGR requires periods > 0")
    if start <= 0 or end <= 0:
        raise ValueError("CAGR requires positive start and end values")
    v = ((end / start) ** (1 / periods) - 1) * 100
    return ToolResult(label, "cagr", f"(({end} / {start})^(1/{periods}) - 1) × 100", {"start": start, "end": end, "periods": periods}, v, "%")


def difference(a: float, b: float, label: str = "Difference") -> ToolResult:
    return ToolResult(label, "difference", f"{b} - {a}", {"from": a, "to": b}, b - a)


def average(values: list[float], label: str = "Average") -> ToolResult:
    if not values:
        raise ValueError("Average of empty list")
    return ToolResult(label, "average", f"sum({values}) / {len(values)}", {"values": values}, sum(values) / len(values))


def total(values: list[float], label: str = "Total") -> ToolResult:
    return ToolResult(label, "sum", f"sum({values})", {"values": values}, sum(values))


def ratio(numerator: float, denominator: float, label: str = "Ratio") -> ToolResult:
    if denominator == 0:
        raise ValueError("Ratio undefined: denominator is zero")
    return ToolResult(label, "ratio", f"{numerator} / {denominator}", {"numerator": numerator, "denominator": denominator}, numerator / denominator)


def margin(profit: float, revenue: float, label: str = "Margin") -> ToolResult:
    if revenue == 0:
        raise ValueError("Margin undefined: revenue is zero")
    return ToolResult(label, "margin", f"({profit} / {revenue}) × 100", {"profit": profit, "revenue": revenue}, profit / revenue * 100, "%")


_SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "mn": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9, "b": 1e9, "trillion": 1e12, "tn": 1e12}
_MONEY_RE = re.compile(r"^\s*(\()?\s*[$€£₹]?\s*(-)?\s*([\d,]*\.?\d+)\s*(%|[a-zA-Z]+)?\s*(\))?\s*$")


def parse_money(text: str) -> float:
    """'$21.4 billion' -> 21.4e9; '(1,234)' -> -1234; '12.5%' -> 12.5."""
    m = _MONEY_RE.match(str(text).replace("US", "").replace("USD", ""))
    if not m:
        raise ValueError(f"Cannot parse number: {text!r}")
    paren, neg, num, suffix, _ = m.groups()
    value = float(num.replace(",", ""))
    if suffix and suffix != "%":
        scale = _SCALE.get(suffix.lower())
        if scale is None:
            raise ValueError(f"Unknown unit suffix: {suffix!r}")
        value *= scale
    return -value if (paren or neg) else value


OPERATIONS = {
    "percentage_change": lambda i, l: percentage_change(i["old"], i["new"], l),
    "growth_rate": lambda i, l: growth_rate(i["old"], i["new"], l),
    "cagr": lambda i, l: cagr(i["start"], i["end"], i["periods"], l),
    "difference": lambda i, l: difference(i["from"], i["to"], l),
    "average": lambda i, l: average(list(i["values"]), l),
    "sum": lambda i, l: total(list(i["values"]), l),
    "ratio": lambda i, l: ratio(i["numerator"], i["denominator"], l),
    "margin": lambda i, l: margin(i["profit"], i["revenue"], l),
    "calculator": lambda i, l: ToolResult(l, "calculator", str(i["expression"]), dict(i), calculator(i["expression"])),
}


def run_operation(operation: str, inputs: dict, label: str = "") -> ToolResult:
    fn = OPERATIONS.get(operation)
    if not fn:
        raise ValueError(f"Unknown operation: {operation}")
    try:
        return fn(inputs, label or operation.replace("_", " ").title())
    except KeyError as e:
        raise ValueError(f"Missing input {e} for {operation}") from e
