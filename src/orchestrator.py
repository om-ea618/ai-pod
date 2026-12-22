# The full pod: research -> debate -> risk -> PM -> fact check.
# If the fact check fails, the PM gets the exact errors and one chance to fix
# them. A trade risk rejected can never come out as "trade".

import json
import logging

from src.debate import run_debate
from src.engine import run_agent
from src.book import record_proposal
from src.fact_check import check_pm
from src.memo import render_memo
from src.research import run_research
from src.schemas import PMDecision
from src.tracing import Timer, Tracer

log = logging.getLogger(__name__)
MAX_PM_REVISIONS = 1


def run_pod(a: str, b: str, tracer: Tracer | None = None, client=None) -> dict:
    tracer = tracer or Tracer()
    with Timer() as total:
        research = run_research(a, b, tracer, client)
        debate = run_debate(research, tracer, client)
        sheet, rd = debate["fact_sheet"], debate["risk_decision"]

        payload = {
            "research": {n: r.model_dump() for n, r in research["reports"].items()},
            "fact_sheet": {**sheet, "risk_decision": rd.model_dump()},
            "bull_case": debate["bull"].model_dump(),
            "bear_case": debate["bear"].model_dump(),
            "risk_decision": rd.model_dump(),
        }
        earlier = [("bull.key_numbers", debate["bull"].key_numbers),
                   ("bear.key_numbers", debate["bear"].key_numbers)]
        # the PM may also quote the risk numbers (size, stop, max loss)
        check_sheet = {**sheet, "risk_decision": rd.model_dump(),
                       "risk_assessment": debate["risk_assessment"].model_dump()}

        for attempt in range(MAX_PM_REVISIONS + 1):
            pm = run_agent("pm", payload, PMDecision, tracer, client)
            fc = check_pm(pm, check_sheet, earlier)
            tracer.log(event="fact_check", attempt=attempt + 1, status=fc.status,
                       **fc.model_dump())
            pm_issues = [i for i in fc.failed + fc.unverified_text if i.where.startswith("pm")]
            if not pm_issues or attempt == MAX_PM_REVISIONS:
                break
            log.warning("fact check found %d issue(s) in the PM memo; sending back", len(pm_issues))
            payload["fact_check_errors"] = [i.model_dump() for i in pm_issues]

        if pm.decision == "trade" and not rd.approved:     # code has the last word
            pm = pm.model_copy(update={"decision": "pass"})
            tracer.log(event="override", reason="risk rejected; PM trade changed to pass")

        if record_proposal(tracer.run_id, rd, pm):
            tracer.log(event="proposal_recorded", table="pod_proposals")

    result = {"run_id": tracer.run_id, "pair": [a.upper(), b.upper()],
              "research": research["reports"], **debate, "pm": pm, "fact_check": fc,
              "seconds": total.seconds, "totals": tracer.totals()}
    memo = render_memo(result)
    (tracer.dir / "memo.md").write_text(memo)
    tracer.save("result.json", {k: (v.model_dump() if hasattr(v, "model_dump") else v)
                                for k, v in result.items() if k != "research"}
                | {"research": {n: r.model_dump() for n, r in research["reports"].items()}})
    result["memo"] = memo
    return result
