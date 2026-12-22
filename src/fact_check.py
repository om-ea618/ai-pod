# The fact-checker is plain code, not an AI. It checks two things:
#   1. every cited number points to a real path and matches the data
#   2. every number written in the memo's text matches some number in the data
# A model can't "explain away" a mismatch here: it either matches or it doesn't.

import math
import re

from pydantic import BaseModel

from src.facts import resolve

TOL = 0.005  # 0.5% relative tolerance, for rounding in display


class FactIssue(BaseModel):
    where: str
    detail: str


class FactCheckReport(BaseModel):
    checked: int
    verified: int
    failed: list[FactIssue]
    unverified_text: list[FactIssue]

    @property
    def status(self) -> str:
        if self.failed:
            return "fail"
        return "warn" if self.unverified_text else "pass"


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=TOL, abs_tol=1e-9)


def _matches(value: float, actual) -> bool:
    if not isinstance(actual, (int, float)) or isinstance(actual, bool):
        return False
    # allow the same number written as a percent (0.1014 -> 10.14)
    return _close(value, actual) or _close(value, actual * 100)


def check_cited(numbers, sheet: dict, where: str) -> tuple[int, list[FactIssue]]:
    issues = []
    for n in numbers:
        try:
            actual = resolve(sheet, n.path)
        except (KeyError, IndexError, ValueError, TypeError):
            issues.append(FactIssue(where=where, detail=f"'{n.label}': path {n.path} doesn't exist"))
            continue
        if not _matches(n.value, actual):
            issues.append(FactIssue(where=where,
                                    detail=f"'{n.label}': wrote {n.value}, data says {actual} ({n.path})"))
    return len(numbers), issues


def _all_numbers(node) -> list[float]:
    if isinstance(node, bool):
        return []
    if isinstance(node, (int, float)):
        return [float(node)]
    if isinstance(node, dict):
        return [x for v in node.values() for x in _all_numbers(v)]
    if isinstance(node, list):
        return [x for v in node for x in _all_numbers(v)]
    return []


NUM = re.compile(r"(?P<dollar>\$)?(?P<num>-?\d[\d,]*\.?\d*)\s*(?P<suffix>%|[BMK]\b|billion|million)?", re.I)
NOT_DATA = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b(?:10-[KQ]|20-F|8-K)\b")
SCALE = {"b": 1e9, "billion": 1e9, "m": 1e6, "million": 1e6, "k": 1e3}


def _text_number_ok(m: re.Match, facts: list[float]) -> bool | None:
    """True if the written number matches the data, False if not,
    None if it isn't a data number at all (years, '6 months', '5/10')."""
    raw = m.group("num").replace(",", "").rstrip(".")
    try:
        x = float(raw)
    except ValueError:
        return None
    suffix = (m.group("suffix") or "").lower()
    if not suffix and not m.group("dollar"):
        if 1990 <= x <= 2100 or (x.is_integer() and abs(x) <= 12):
            return None            # a year, a count, a horizon or a score
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    half_step = 0.5 * 10 ** -decimals   # "12.5%" may stand for 12.46..12.54

    candidates = []
    for f in facts:
        if suffix == "%":
            candidates += [f * 100, f]
        elif suffix in SCALE:
            candidates.append(f / SCALE[suffix])
        else:
            candidates += [f, f * 100]
    if not raw.startswith("-"):
        # "fell 2.95%" is the honest way to write a growth of -0.0295
        candidates += [abs(c) for c in candidates]
    # must round to exactly what was written: 12.54% may be shown as 12.5%, never 12.6%
    return any(abs(c - x) <= half_step + 1e-9 for c in candidates)


def check_text(texts: dict[str, str], sheet: dict) -> list[FactIssue]:
    facts = _all_numbers(sheet)
    issues = []
    for where, text in texts.items():
        text = NOT_DATA.sub(" ", text or "")       # dates and form names aren't figures
        for m in NUM.finditer(text):
            ok = _text_number_ok(m, facts)
            if ok is False:
                issues.append(FactIssue(where=where, detail=f"'{m.group(0).strip()}' not found in the data"))
    return issues


def check_pm(pm, sheet: dict, earlier: list[tuple[str, list]] = ()) -> FactCheckReport:
    total, failed = check_cited(pm.key_numbers, sheet, "pm.key_numbers")
    for where, nums in earlier:
        n, issues = check_cited(nums, sheet, where)
        total += n
        failed += issues
    text = {"pm.thesis": pm.thesis, "pm.bear_response": pm.bear_response,
            "pm.exit_plan": pm.exit_plan, "pm.title": pm.title,
            **{f"pm.reasons[{i}]": r for i, r in enumerate(pm.reasons)},
            **{f"pm.risks[{i}]": r for i, r in enumerate(pm.risks)}}
    unverified = check_text(text, sheet)
    return FactCheckReport(checked=total, verified=total - len(failed),
                           failed=failed, unverified_text=unverified)
