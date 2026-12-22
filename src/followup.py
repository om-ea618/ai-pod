# Lets a reviewer question a past call. The PM agent answers from the same
# data the decision used, every number is checked like the memo's, and the
# question and answer are kept with the run.

import json
from datetime import datetime, timezone

from src.config import ROOT
from src.engine import run_agent
from src.fact_check import check_cited, check_text
from src.schemas import FollowUpAnswer
from src.tracing import Tracer


def ask(run_id: str, question: str, client=None) -> dict:
    d = ROOT / "runs" / run_id
    r = json.loads((d / "result.json").read_text())
    memo = (d / "memo.md").read_text() if (d / "memo.md").exists() else ""
    sheet = {**r["fact_sheet"], "risk_decision": r["risk_decision"], "risk_assessment": r["risk_assessment"]}
    payload = {"question": question, "memo": memo, "pm_decision": r["pm"], "bull_case": r["bull"],
               "bear_case": r["bear"], "fact_sheet": sheet}
    if r.get("as_of"):
        payload["decision_date"] = f"This call was made as of {r['as_of']}. Answer from that date's data only."
    answer = run_agent("followup", payload, FollowUpAnswer, Tracer(run_id), client)
    _, failed = check_cited(answer.numbers_used, sheet, "answer.numbers_used")
    flagged = check_text({"answer": answer.answer}, sheet)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "question": question,
             **answer.model_dump(), "issues": [i.detail for i in failed + flagged]}
    with open(d / "followups.jsonl", "a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def history(run_id: str) -> list[dict]:
    path = ROOT / "runs" / run_id / "followups.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]
