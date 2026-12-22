# One flat "fact sheet" of every number the agents are allowed to cite.
# Later agents point at numbers with paths like "COST.ratios.revenue_growth"
# and the fact-checker resolves those paths to verify the values.

import re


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
    m = sources.get("market")
    if m:
        sheet["market"] = {"as_of": m["as_of"], **m["stocks"], "pair": m["pair"]}
        for t, stock in m["stocks"].items():
            if t in sheet:
                sheet[t]["valuation"] = valuation(stock.get("market_cap"), sheet[t])
    return sheet


def valuation(market_cap: float | None, company: dict) -> dict:
    """P/E, P/S and FCF yield from today's market cap and the latest 10-K.
    Computed here so no agent ever has to do the division itself."""
    latest, ratios = company["latest"], company["ratios"]
    ni, rev, fcf = latest.get("net_income"), latest.get("revenue"), ratios.get("free_cash_flow")
    if not market_cap:
        return {"market_cap": None, "note": "market cap unavailable"}
    out = {"market_cap": market_cap}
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
