# The agent engine. Every agent is the same thing underneath:
#   a role (prompt file) + input data + an output schema.
# The model is forced to answer through a "tool" whose input is the schema,
# so we always get structured data back. Pydantic then validates it; if it
# fails, the model is shown the error and asked again (up to max_retries).

import copy
import json
import re
import logging

import anthropic
from pydantic import BaseModel, ValidationError

from src.config import ROOT, load_config
from src.tracing import Timer, Tracer, estimate_cost

log = logging.getLogger(__name__)
_client = None
_AUTO_TOOL_MODELS: set[str] = set()   # models that reject forced tool use (learned at runtime)


def _is_tool_choice_unsupported(err: Exception) -> bool:
    return isinstance(err, anthropic.BadRequestError) and "tool_choice" in str(err)


class AccountError(RuntimeError):
    """The API account can't serve requests: no credit, bad key, no access.
    Retrying or moving to the next pair won't help, so everything stops."""


def _account_problem(e: Exception) -> str | None:
    msg = str(e).lower()
    if "credit balance" in msg:
        return "The Anthropic account is out of credit. Add credit in the Claude Console and run again."
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return "The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in .env."
    return None


def _create(client, model: str, **kwargs):
    try:
        return _create_once(client, model, **kwargs)
    except AccountError:
        raise
    except Exception as e:
        problem = _account_problem(e)
        if problem:
            raise AccountError(problem) from e
        raise


def _create_once(client, model: str, **kwargs):
    """Force the model to answer through the tool when it allows that. Some
    models reject forced tool use; for those, fall back to letting the model
    choose (the prompt tells it to call submit_report, and validation plus
    retries still guarantee the structure). The fallback is remembered."""
    forced = {"type": "tool", "name": "submit_report"}
    if model not in _AUTO_TOOL_MODELS:
        try:
            return client.messages.create(model=model, tool_choice=forced, **kwargs)
        except Exception as e:
            if not _is_tool_choice_unsupported(e):
                raise
            _AUTO_TOOL_MODELS.add(model)
            log.info("%s rejects forced tool use; switching to tool_choice=auto", model)
    return client.messages.create(model=model, tool_choice={"type": "auto"}, **kwargs)


def get_client():
    global _client
    if _client is None:
        # reads ANTHROPIC_API_KEY from the environment. The SDK retries rate
        # limits, overloads and dropped connections with backoff on its own.
        _client = anthropic.Anthropic(max_retries=4, timeout=120)
    return _client


def load_prompt(agent: str) -> str:
    return (ROOT / "prompts" / f"{agent}.md").read_text()


def model_for(agent: str) -> str:
    cfg = load_config()
    return cfg["models"][cfg["agents"][agent]]


def inline_refs(schema: dict) -> dict:
    """Pydantic puts nested models under $defs and points to them with $ref.
    Inline them so the tool schema is one self-contained object."""
    schema = copy.deepcopy(schema)
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


class AgentError(RuntimeError):
    pass



TAG = re.compile(r'<(?:parameter name="(?P<p>\w+)"|(?P<t>\w+))>(?P<v>.*?)</(?:parameter|(?P=t))>', re.S)


def _parse_leaked(value: str):
    value = value.strip()
    try:
        return json.loads(value)
    except ValueError:
        return value


def _unpack_tag_leaks(raw: dict, fields: set[str]) -> dict:
    """Small models sometimes write the rest of the answer inside one string field:
    {"as_of": "2026-12-21</as_of>\n<stocks>[...]</stocks>..."}. Pull those fields back out."""
    for key, value in list(raw.items()):
        if not isinstance(value, str) or "</" not in value:
            continue
        found = {}
        for m in TAG.finditer(value):
            name = m.group("p") or m.group("t")
            if name in fields:
                found[name] = _parse_leaked(m.group("v"))
        if not found:
            continue
        own = re.split(r"</?\w+[^>]*>", value, maxsplit=1)[0].strip()
        raw[key] = found.pop(key, own)
        for name, v in found.items():
            raw.setdefault(name, v)
    return raw


def repair_output(raw, output_model: type[BaseModel]):
    """Fix two harmless, common slips before validating:
    1. a list or object sent as a JSON string ('[{...}]' instead of [{...}])
    2. a list that is longer than its max_length (keep the first items)
    Anything else, like a wrong type or a missing field, still fails validation."""
    if not isinstance(raw, dict):
        return raw
    fixed = _unpack_tag_leaks(dict(raw), set(output_model.model_fields))
    for name, field in output_model.model_fields.items():
        value = fixed.get(name)
        if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
            try:
                # raw_decode reads the first complete JSON value and ignores
                # anything the model left after it, like a stray "}]"
                fixed[name] = value = json.JSONDecoder().raw_decode(value.strip())[0]
            except ValueError:
                pass
        if isinstance(value, list):
            max_len = next((m.max_length for m in field.metadata
                            if getattr(m, "max_length", None) is not None), None)
            if max_len is not None and len(value) > max_len:
                fixed[name] = value[:max_len]
    return fixed


def run_agent(agent: str, payload: dict, output_model: type[BaseModel],
              tracer: Tracer, client=None) -> BaseModel:
    client = client or get_client()
    cfg = load_config()["models"]
    model = model_for(agent)
    tool = {
        "name": "submit_report",
        "description": f"Submit the {agent} report. This is the only way to answer.",
        "input_schema": inline_refs(output_model.model_json_schema()),
    }
    messages = [{"role": "user", "content":
                 "Here is your input data as JSON:\n\n" + json.dumps(payload, indent=2, default=str)}]

    first_message = list(messages)
    last = cfg["max_retries"] + 1
    for attempt in range(1, last + 1):
        if attempt == last and last > 1 and model != cfg["strong"]:
            log.info("%s: escalating to %s for the final attempt", agent, cfg["strong"])
            model, messages = cfg["strong"], list(first_message)
        with Timer() as t:
            resp = _create(
                client, model,
                max_tokens=cfg["max_tokens"],
                system=load_prompt(agent),
                tools=[tool],
                messages=messages,
            )
        block = next((b for b in resp.content if b.type == "tool_use"), None)
        raw = block.input if block else None

        try:
            if getattr(resp, "stop_reason", None) == "max_tokens":
                raise AgentError("answer was cut off at max_tokens; resubmit a shorter, complete answer")
            if raw is None:
                raise AgentError("model did not call submit_report")
            result = output_model.model_validate(repair_output(raw, output_model))
            error = None
        except (ValidationError, AgentError) as e:
            result, error = None, str(e)

        tracer.log(event="agent_call", agent=agent, model=model, attempt=attempt,
                   input_tokens=resp.usage.input_tokens,
                   output_tokens=resp.usage.output_tokens,
                   seconds=t.seconds,
                   cost_usd=estimate_cost(model, resp.usage.input_tokens, resp.usage.output_tokens),
                   valid=error is None, error=error,
                   output=raw)

        if result is not None:
            return result

        log.warning("%s output failed validation (attempt %d): %s", agent, attempt, error)
        if block is None:
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": "Answer by calling submit_report."})
        else:
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": [{
                "type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": f"Validation failed, fix these and resubmit:\n{error}"}]})

    first_line = (error or "").splitlines()
    detail = "; ".join(first_line[:3])
    raise AgentError(f"{agent} failed validation after {cfg['max_retries'] + 1} attempts. "
                     f"Last error: {detail}")
