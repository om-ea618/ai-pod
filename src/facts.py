# One flat "fact sheet" of every number the agents are allowed to cite.
# Later agents point at numbers with paths like "COST.ratios.revenue_growth"
# and the fact-checker resolves those paths to verify the values.

import re

from src.forecast import forecast


def build_fact_sheet(sources: dict) -> dict:
    sheet = {}
    for name, data in sources.items():
        if name.startswith("fundamentals_"):
            t = data["ticker"]
            sheet[t] = {
                "company": data["company"],
                "ratios": data["ratios"],
                "latest": {m: v["values"][0]["value"] for m, v in data["metrics"].items()
                           if not v.get("stale")},
            }
            sheet[t]["source"] = filing_source(data)
            if data.get("recent"):                 # 10-Q figures since the last 10-K
                sheet[t]["recent"] = data["recent"]
            street = data.get("street") or {}
            if street.get("consensus") or street.get("crowding"):
                sheet[t]["street"] = {k: v for k, v in street.items() if k != "source"}
            sheet[t]["forecast"] = forecast(data.get("metrics", {}), data.get("shares_outstanding"), street)
    for t, r in (sources.get("earnings") or {}).get("releases", {}).items():
        if t in sheet and "text" in r:
            sheet[t]["earnings_release"] = {"filed": r["filed"], "url": r["url"], "figures": r.get("figures", [])}
    m = sources.get("market")
    if m:
        sheet["market"] = {"as_of": m["as_of"], **m["stocks"], "pair": m["pair"]}
        for t, stock in m["stocks"].items():
            if t in sheet:
                sheet[t]["valuation"] = valuation(stock.get("market_cap"), sheet[t])
    return sheet


def filing_source(data: dict) -> dict:
    """Which 10-K the fundamentals came from, with a link to it on EDGAR.
    Everything here is text, so none of it can be mistaken for a data number."""
    rev = (data.get("metrics", {}).get("revenue") or {}).get("values") or [{}]
    latest, cik = rev[0], str(data.get("cik") or "")
    out = {"form": "10-K", "fiscal_year_end": latest.get("period_end"), "filed": latest.get("filed"),
           "accession": latest.get("accession")}
    if cik and latest.get("accession"):
        out["url"] = (f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
                      f"{latest['accession'].replace('-', '')}/")
    elif cik:
        out["url"] = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-K"
    return out


def valuation(market_cap: float | None, company: dict) -> dict:
    """P/E, P/S and FCF yield from market value and the freshest filed figures:
    trailing twelve months when 10-Qs exist, otherwise the latest 10-K.
    Computed here so no agent ever has to do the division itself."""
    latest, ratios, recent = company["latest"], company["ratios"], company.get("recent") or {}
    if not market_cap:
        return {"market_cap": None, "note": "market value unavailable"}
    ttm = "net_income_ttm" in recent
    ni = recent["net_income_ttm"] if ttm else latest.get("net_income")
    rev = recent.get("revenue_ttm") if ttm else latest.get("revenue")
    fcf = recent.get("free_cash_flow_ttm") if ttm and "free_cash_flow_ttm" in recent else ratios.get("free_cash_flow")
    out = {"market_cap": market_cap,
           "basis": f"trailing 12 months to {recent['period_end']}" if ttm
           else f"fiscal year ending {ratios.get('fiscal_year_end')}",
           "earnings_used": ni, "revenue_used": rev, "free_cash_flow_used": fcf}
    out["pe_ratio"] = round(market_cap / ni, 1) if ni and ni > 0 else None
    out["price_to_sales"] = round(market_cap / rev, 2) if rev else None
    out["fcf_yield"] = round(fcf / market_cap, 4) if fcf is not None else None
    return out


def resolve(sheet: dict, path: str):
    """'COST.ratios.gross_margin' -> 0.1282. Raises KeyError if the path is wrong."""
    node = sheet
    for part in re.findall(r"[^.\[\]]+", path):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node
