# An earnings forecast for the fiscal year in progress, built the way an
# analyst's first model is built, and set against consensus.
#
#   revenue still to come  = last year's same months x (1 + growth)
#   full-year revenue      = revenue reported so far this year + revenue still to come
#   full-year net income   = net income so far + revenue still to come x this year's net margin
#   EPS                    = full-year net income / shares outstanding
#
# The base case grows the rest of the year at the year-to-date rate. Bear and
# bull move that rate 5 points either way. Everything is computed here, in
# code, and the same formulas are written into the Excel model.

SCENARIO_STEP = 0.05


def _value(metrics: dict, name: str, i: int = 0):
    vals = (metrics.get(name) or {}).get("values") or []
    return vals[i]["value"] if len(vals) > i else None


def inputs(metrics: dict, shares: float | None) -> dict | None:
    """The handful of filed figures the forecast needs. None if revenue or net income is missing."""
    rev_fy, ni_fy = _value(metrics, "revenue"), _value(metrics, "net_income")
    if not rev_fy or ni_fy is None:
        return None
    rev = (metrics.get("revenue") or {}).get("recent")
    ni = (metrics.get("net_income") or {}).get("recent")
    same_period = rev and ni and rev["period_end"] == ni["period_end"]
    fy_end = metrics["revenue"]["values"][0]["period_end"]
    out = {"last_fy_end": fy_end, "revenue_last_fy": rev_fy, "net_income_last_fy": ni_fy,
           "shares": shares, "months_reported": 0, "revenue_ytd": 0.0, "revenue_ytd_prior_year": 0.0,
           "net_income_ytd": 0.0}
    if same_period:
        out.update(months_reported=rev["months"], ytd_period_end=rev["period_end"],
                   revenue_ytd=rev["ytd"], revenue_ytd_prior_year=rev["ytd_prior_year"], net_income_ytd=ni["ytd"])
    # the growth to assume for the rest of the year: year to date if there is one, else last year's
    if same_period and rev.get("ytd_growth") is not None:
        out["growth_base"], out["growth_basis"] = rev["ytd_growth"], f"year to date, {rev['months']} months"
    else:
        prev = _value(metrics, "revenue", 1)
        out["growth_base"] = round(rev_fy / prev - 1, 4) if prev else 0.0
        out["growth_basis"] = "last fiscal year"
    return out


def project(i: dict, growth: float) -> dict:
    rest_last_year = i["revenue_last_fy"] - i["revenue_ytd_prior_year"]
    rest = rest_last_year * (1 + growth)
    revenue = i["revenue_ytd"] + rest
    margin = (i["net_income_ytd"] / i["revenue_ytd"] if i["revenue_ytd"] > 0
              else i["net_income_last_fy"] / i["revenue_last_fy"])
    net_income = i["net_income_ytd"] + rest * margin
    eps = net_income / i["shares"] if i.get("shares") else None
    return {"growth_rest_of_year": round(growth, 4), "revenue": round(revenue), "net_margin": round(margin, 4),
            "net_income": round(net_income), "eps": None if eps is None else round(eps, 2)}


def forecast(metrics: dict, shares: float | None, street: dict | None = None) -> dict:
    i = inputs(metrics, shares)
    if not i:
        return {"note": "revenue or net income missing from the filings, no forecast"}
    g = i["growth_base"]
    cases = {"bear": project(i, g - SCENARIO_STEP), "base": project(i, g), "bull": project(i, g + SCENARIO_STEP)}
    out = {"inputs": i, "base": cases["base"], "bear": cases["bear"], "bull": cases["bull"]}

    cons = (street or {}).get("consensus") or {}
    c_eps, c_rev, c_last = cons.get("eps_current_year"), cons.get("revenue_current_year"), cons.get("eps_last_year")
    base = cases["base"]
    if c_eps and shares:                        # from unrounded EPS, as the Excel model does
        vs = lambda case: round(cases[case]["net_income"] / shares / c_eps - 1, 4)
        out["eps_vs_consensus"], out["bear_eps_vs_consensus"], out["bull_eps_vs_consensus"] = \
            vs("base"), vs("bear"), vs("bull")
    if c_rev:
        out["revenue_vs_consensus"] = round(base["revenue"] / c_rev - 1, 4)
    # Consensus is usually "adjusted" EPS; filings are GAAP. Last year's figures
    # show how far apart the two definitions are for this company.
    if c_last and shares:
        filed_last = i["net_income_last_fy"] / shares
        gap = round(filed_last / c_last - 1, 4)
        out["basis_check"] = {"filed_eps_last_year": round(filed_last, 2), "consensus_eps_last_year": c_last,
                              "difference": gap, "comparable": abs(gap) <= 0.10}
    return out
