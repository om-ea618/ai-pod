# Engine tests with a fake Claude client: no API key, no cost.

from types import SimpleNamespace

import json
import pytest

from src.engine import AgentError, inline_refs, run_agent
from src.schemas import FundamentalsReport
from src.tracing import Tracer

GOOD = {
    "ticker": "AAA", "company": "Test Co", "fiscal_year_end": "2025-12-31",
    "summary": "Healthy.", "strengths": ["growing"], "weaknesses": ["thin margins"],
    "key_numbers": [
        {"label": "Gross margin", "value": 0.4, "unit": "ratio", "source_field": "ratios.gross_margin"},
        {"label": "Net margin", "value": 0.1, "unit": "ratio", "source_field": "ratios.net_margin"},
        {"label": "Revenue", "value": 1000, "unit": "USD", "source_field": "metrics.revenue.values[0]"},
    ],
    "quality_score": 7, "confidence": "high",
}


class FakeClient:
    """Returns the queued outputs one per call, like the real API would."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        out = self.outputs.pop(0)
        content = [SimpleNamespace(type="tool_use", id=f"t{self.calls}", input=out)]
        return SimpleNamespace(content=content,
                               usage=SimpleNamespace(input_tokens=100, output_tokens=50))


@pytest.fixture
def tracer(tmp_path, monkeypatch):
    import src.tracing as tr
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    return Tracer("test-run")


def test_valid_output_passes_first_time(tracer):
    client = FakeClient([GOOD])
    report = run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)
    assert report.quality_score == 7
    assert client.calls == 1
    assert tracer.totals()["agent_calls"] == 1


def test_bad_output_is_retried_then_fixed(tracer):
    bad = {**GOOD, "quality_score": 42}          # out of range
    client = FakeClient([bad, GOOD])
    report = run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)
    assert report.quality_score == 7
    assert client.calls == 2
    assert tracer.records[0]["valid"] is False


def test_gives_up_after_max_retries(tracer):
    bad = {**GOOD, "confidence": "very sure"}
    client = FakeClient([bad, bad, bad])
    with pytest.raises(AgentError):
        run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)
    assert client.calls == 3


def test_schema_has_no_refs_left():
    schema = inline_refs(FundamentalsReport.model_json_schema())
    assert "$ref" not in str(schema) and "$defs" not in schema


def test_falls_back_when_model_rejects_forced_tool_use(tracer):
    import anthropic
    import src.engine as engine

    def rejection():
        # build the SDK's 400 error without a real HTTP response
        err = anthropic.BadRequestError.__new__(anthropic.BadRequestError)
        Exception.__init__(err, "tool_choice: type tool not supported for this model")
        return err

    class PickyClient(FakeClient):
        def create(self, **kwargs):
            if kwargs["tool_choice"]["type"] == "tool":
                raise rejection()
            return super().create(**kwargs)

    engine._AUTO_TOOL_MODELS.clear()
    client = PickyClient([GOOD, GOOD])
    run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)
    assert engine.model_for("fundamentals") in engine._AUTO_TOOL_MODELS
    run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)   # no second rejection
    assert client.calls == 2
    engine._AUTO_TOOL_MODELS.clear()


def test_repair_output_fixes_json_strings_and_long_lists():
    from src.engine import repair_output
    from src.schemas import MarketReport
    kn = [{"label": f"n{i}", "value": i, "source_field": "x"} for i in range(11)]
    raw = {"stocks": json.dumps([{"ticker": "A"}, {"ticker": "B"}]), "key_numbers": kn}
    fixed = repair_output(raw, MarketReport)
    assert isinstance(fixed["stocks"], list) and len(fixed["stocks"]) == 2
    assert len(fixed["key_numbers"]) == 8
    assert raw["key_numbers"] is kn and len(kn) == 11   # input not changed


def test_repair_unpacks_fields_leaked_into_a_string():
    from src.engine import repair_output
    from src.schemas import MarketReport
    raw = {"as_of": '2026-12-21</as_of>\n<relative_strength>KO stronger</relative_strength>\n'
                    '<pair_behavior>tight</pair_behavior>\n<confidence>medium</confidence>\n'
                    '<risk_flags>["beta noisy"]</risk_flags>'}
    fixed = repair_output(raw, MarketReport)
    assert fixed["as_of"] == "2026-12-21"
    assert fixed["pair_behavior"] == "tight" and fixed["risk_flags"] == ["beta noisy"]


def test_final_attempt_escalates_to_strong_model(tracer):
    class Recording(FakeClient):
        def create(self, **kwargs):
            self.models = getattr(self, "models", []) + [kwargs["model"]]
            return super().create(**kwargs)

    bad = {**GOOD, "confidence": "very sure"}
    client = Recording([bad, bad, GOOD])
    run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, client)
    assert client.models == ["claude-haiku-5-5", "claude-haiku-5-5", "claude-sonnet-5-5"]


def test_out_of_credit_stops_everything(tracer):
    from src.engine import AccountError

    class Broke:
        messages = property(lambda self: self)

        def create(self, **kw):
            raise RuntimeError("400 Your credit balance is too low to access the Anthropic API")
    with pytest.raises(AccountError, match="out of credit"):
        run_agent("fundamentals", {"x": 1}, FundamentalsReport, tracer, Broke())


def test_optional_inputs_dont_hide_an_account_error(tracer):
    from src.engine import AccountError
    from src.research import _no_news, _optional

    def broke():
        raise AccountError("out of credit")
    with pytest.raises(AccountError):
        _optional("news", broke, _no_news, tracer)


def test_repair_ignores_junk_after_a_list_sent_as_text():
    from src.engine import repair_output
    from src.schemas import EarningsReport
    raw = {"data_gaps": '["UNH release is truncated"]}]'}
    assert repair_output(raw, EarningsReport)["data_gaps"] == ["UNH release is truncated"]
