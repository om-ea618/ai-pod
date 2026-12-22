# The forecast as an Excel model an analyst can open and change. Inputs are
# the filed figures (blue), the growth assumption is the one lever (yellow),
# and every other cell is a formula, so changing the lever reprices the year.
# The math is the same as src/forecast.py.

from io import BytesIO

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

FONT = "Arial"
BLUE, BLACK, GREEN = "0000FF", "000000", "008000"
YELLOW = PatternFill("solid", fgColor="FFFF00")
RULE = Border(bottom=Side(style="thin", color="000000"))
USD_M = '$#,##0;($#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
EPS = '$0.00;($0.00);"-"'


def _font(color=BLACK, bold=False):
    return Font(name=FONT, size=10, color=color, bold=bold)


def _company_sheet(wb, ticker: str, company: str, fc: dict, cons: dict, src: dict):
    i = fc["inputs"]
    ws = wb.create_sheet(ticker)
    ws.column_dimensions["A"].width = 46
    for col in "BCD":
        ws.column_dimensions[col].width = 16
    ws["A1"] = f"{company} ({ticker}): forecast for the fiscal year in progress"
    ws["A1"].font = _font(bold=True)
    ws["A2"] = "Blue: filed figures. Yellow: the assumption to change. Black: formulas. $ in millions."
    ws["A2"].font = _font("666666")

    rows = [
        ("Inputs from filings", None, None),
        ("Revenue, last fiscal year ($mm)", i["revenue_last_fy"] / 1e6, USD_M),
        ("Net income, last fiscal year ($mm)", i["net_income_last_fy"] / 1e6, USD_M),
        ("Revenue, this year to date ($mm)", i["revenue_ytd"] / 1e6, USD_M),
        ("Revenue, same months last year ($mm)", i["revenue_ytd_prior_year"] / 1e6, USD_M),
        ("Net income, this year to date ($mm)", i["net_income_ytd"] / 1e6, USD_M),
        ("Shares outstanding (mm)", (i["shares"] or 0) / 1e6, "#,##0.0"),
        ("Consensus EPS, this fiscal year", cons.get("eps_current_year") or 0, EPS),
        ("Consensus revenue, this fiscal year ($mm)", (cons.get("revenue_current_year") or 0) / 1e6, USD_M),
    ]
    r = 4
    for label, value, fmt in rows:
        ws.cell(r, 1, label).font = _font(bold=value is None)
        if value is not None:
            c = ws.cell(r, 2, value)
            c.font, c.number_format = _font(BLUE), fmt
        r += 1
    # input rows: 5 rev_fy, 6 ni_fy, 7 rev_ytd, 8 rev_ytd_prior, 9 ni_ytd, 10 shares, 11 cons_eps, 12 cons_rev
    months = i["months_reported"]
    note = (f"10-Q covering {months} months to {i.get('ytd_period_end')}" if months
            else "no 10-Q yet this year: the whole year is projected")
    ws["C7"] = note
    ws["C7"].font = _font("666666")
    ws["B5"].comment = Comment(f"SEC 10-K, fiscal year ending {i['last_fy_end']}. {src.get('url', '')}", "AI Pod")
    ws["B11"].comment = Comment("Yahoo Finance consensus, usually adjusted (non-GAAP) EPS", "AI Pod")

    ws["A14"] = "Scenario"
    ws["A14"].font = _font(bold=True)
    for col, name in zip("BCD", ["Bear", "Base", "Bull"]):
        cell = ws[f"{col}14"]
        cell.value, cell.font, cell.alignment = name, _font(bold=True), Alignment(horizontal="right")
        cell.border = RULE
    ws["A15"] = f"Growth for the rest of the year (base: {i['growth_basis']})"
    ws["C15"] = i["growth_base"]
    ws["C15"].font, ws["C15"].fill, ws["C15"].number_format = _font(BLUE), YELLOW, PCT
    ws["A16"] = "Scenario step"
    ws["B16"] = 0.05
    ws["B16"].font, ws["B16"].number_format = _font(BLUE), PCT
    ws["B15"], ws["D15"] = "=C15-$B$16", "=C15+$B$16"

    lines = [
        (17, "Revenue still to come, last year ($mm)", "=$B$5-$B$8", USD_M),
        (18, "Revenue still to come, this year ($mm)", "={c}17*(1+{c}15)", USD_M),
        (19, "Full-year revenue ($mm)", "=$B$7+{c}18", USD_M),
        (20, "Net margin assumed for the rest of the year", "=IF($B$7>0,$B$9/$B$7,$B$6/$B$5)", PCT),
        (21, "Full-year net income ($mm)", "=$B$9+{c}18*{c}20", USD_M),
        (22, "EPS", "=IF($B$10>0,{c}21/$B$10,0)", EPS),
        (23, "EPS vs consensus", "=IF($B$11>0,{c}22/$B$11-1,0)", PCT),
        (24, "Revenue vs consensus", "=IF($B$12>0,{c}19/$B$12-1,0)", PCT),
    ]
    for row, label, formula, fmt in lines:
        ws.cell(row, 1, label).font = _font()
        for col in "BCD":
            c = ws[f"{col}{row}"]
            c.value, c.number_format, c.font = formula.format(c=col), fmt, _font()
    for col in "ABCD":
        ws[f"{col}22"].font = _font(bold=True)
    ws["A26"] = ("Consensus is usually adjusted EPS and the filings are GAAP, so one-off items can open a gap "
                 "on their own. Revenue against consensus is the cleaner comparison.")
    ws["A26"].font = _font("666666")
    ws["A26"].alignment = Alignment(wrap_text=True)
    ws.merge_cells("A26:D27")


def build(result: dict) -> bytes:
    """result is a run's result.json. Returns the .xlsx file as bytes."""
    sheet, rd = result["fact_sheet"], result["risk_decision"]
    wb = Workbook()
    summary = wb.active
    summary.title = "Pair"
    summary.column_dimensions["A"].width = 40
    summary["A1"] = f"Long {rd['long']} / short {rd['short']}: forecast against consensus"
    summary["A1"].font = _font(bold=True)
    summary["A2"] = f"Run {result['run_id']}" + (f", as of {result['as_of']}" if result.get("as_of") else "")
    summary["A2"].font = _font("666666")
    headers = ["", "EPS vs consensus", "Revenue vs consensus", "Base EPS", "Consensus EPS"]
    for col, h in enumerate(headers, 1):
        c = summary.cell(4, col, h)
        c.font, c.border = _font(bold=True), RULE
        summary.column_dimensions[c.column_letter].width = max(summary.column_dimensions[c.column_letter].width or 0, 20)
    row = 5
    for side, t in (("Long", rd["long"]), ("Short", rd["short"])):
        fc = sheet.get(t, {}).get("forecast") or {}
        if "inputs" not in fc:
            summary.cell(row, 1, f"{side} {t}: no forecast, revenue or net income missing").font = _font()
            row += 1
            continue
        cons = (sheet[t].get("street") or {}).get("consensus") or {}
        _company_sheet(wb, t, sheet[t].get("company", t), fc, cons, sheet[t].get("source", {}))
        summary.cell(row, 1, f"{side} {t}").font = _font()
        for col, ref, fmt in ((2, "C23", PCT), (3, "C24", PCT), (4, "C22", EPS), (5, "B11", EPS)):
            c = summary.cell(row, col, f"='{t}'!{ref}")
            c.font, c.number_format = _font(GREEN), fmt
        row += 1
    summary.cell(row + 1, 1, "Base case on each sheet. Change the yellow growth cell to reprice the year.").font = \
        _font("666666")
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
