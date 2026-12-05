"""B2 · Adaption gateway: the only module that talks to an AI model.

Every call is charged to the team's Adaption organization credits. ADAPTION_MODEL is normally
"stack/<name>" (e.g. stack/glm-5-3-flash-1), so the call runs through that inference stack in
the Adaption app. The older "stack:<slug>" form and hosted model ids also work.

How a call is made
  - Responses API (POST /api/v1/responses) through the official `adaption` SDK.
  - Per call we switch OFF the stack's tools, agentic memory and self-improvement, and do not
    store the response. Echo answers only from its own documents, and the stack's tools would add
    ~7,700 input tokens to every call (measured: 7,736 tokens with tools vs 26 without).
  - The Responses API has no JSON-schema option, so the schema goes into the instructions; the
    reply is parsed and validated with Pydantic, and one repair call is made if it is invalid.
  - Rate limits, timeouts and outages → ProviderBusy (API: 503 provider_busy with retry_after_s).
    A rejected key, unknown model or exhausted credits → ProviderRejected.
  - Every call, successful or not, is written to echo.llm_calls with tokens, cost and latency.

Status: built.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, TypeVar

import adaption
from pydantic import BaseModel, ValidationError

from core import db
from core.config import get_settings

log = logging.getLogger("echo.llm")
T = TypeVar("T", bound=BaseModel)

CALL_OPTIONS: dict[str, Any] = {"tools": [], "agentic_memory": False, "self_improvement": False, "store": False}
JSON_RULES = (
    "Output format: reply with exactly one JSON object that matches the JSON schema below. "
    "No prose before or after it, no markdown code fences, no comments. "
    "Use null for anything the input does not state; never guess."
)
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)
DEFAULT_RETRY_AFTER_S = 30
MAX_OUTPUT_TOKENS_CAP = 16_000


class ProviderBusy(Exception):
    """Adaption is rate-limited, timing out or down. The API turns this into 503 provider_busy."""

    def __init__(self, message: str, retry_after_s: int | None = DEFAULT_RETRY_AFTER_S) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


class ProviderRejected(Exception):
    """Adaption refused the request: bad key, unknown model or stack, no credits, invalid request."""


class BadModelOutput(Exception):
    """The model's reply was not valid JSON for the schema, even after one repair attempt."""


@dataclass
class CallResult:
    text: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
    latency_ms: int


_client: adaption.Adaption | None = None
_client_lock = threading.Lock()
_spent: float | None = None          # credits spent so far (from echo.llm_calls), kept up to date per call
_spent_lock = threading.Lock()


def model_for(task: str) -> str:
    """The model or stack for a task: ADAPTION_MODEL_<TASK> if set, else ADAPTION_MODEL."""
    s = get_settings()
    return s.task_models.get(task.split(":")[0], s.adaption_model)


def _check_budget() -> None:
    """Refuse new calls once Echo's total recorded spend reaches ADAPTION_BUDGET_CREDITS."""
    global _spent
    if not db.pool_open():
        return
    with _spent_lock:
        if _spent is None:
            try:
                row = db.fetch_one("select coalesce(sum(cost), 0)::float as spent from llm_calls")
                _spent = float(row["spent"]) if row else 0.0
            except Exception as exc:
                log.warning("could not read spend so far: %s", type(exc).__name__)
                return
        limit = get_settings().budget_credits
        if _spent >= limit:
            raise ProviderRejected(f"Echo's Adaption budget of {limit:g} credits is used up "
                                   f"({_spent:.4f} spent). Raise ADAPTION_BUDGET_CREDITS to continue.")


def _add_spend(cost: float | None) -> None:
    global _spent
    if cost is None:
        return
    with _spent_lock:
        if _spent is not None:
            _spent += float(cost)


def client() -> adaption.Adaption:
    global _client
    with _client_lock:
        if _client is None:
            s = get_settings()
            _client = adaption.Adaption(api_key=s.adaption_api_key, timeout=s.llm_timeout_s, max_retries=1)
        return _client


def _retry_after(exc: Exception) -> int:
    response = getattr(exc, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return max(1, min(300, int(float(value)))) if value else DEFAULT_RETRY_AFTER_S
    except ValueError:
        return DEFAULT_RETRY_AFTER_S


def _log_call(task: str, model: str, result: CallResult | None, ok: bool, error: str | None,
              latency_ms: int, document_id: str | None, run_id: str | None) -> None:
    """Record the call in echo.llm_calls. Never lets logging break the call itself."""
    if not db.pool_open():
        return
    try:
        db.execute(
            "insert into llm_calls (task, model, response_model, input_tokens, output_tokens, cost,"
            " latency_ms, ok, error, document_id, run_id) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (task, model, result.model if result else None, result.input_tokens if result else None,
             result.output_tokens if result else None, result.cost if result else None,
             latency_ms, ok, (error or "")[:300] or None, document_id, run_id),
        )
    except Exception as exc:
        log.warning("could not log the %s call: %s", task, type(exc).__name__)


def call_text(task: str, instructions: str, input_text: str, *, max_output_tokens: int = 1024,
              temperature: float | None = None, document_id: str | None = None,
              run_id: str | None = None, model: str | None = None, timeout_s: float | None = None) -> CallResult:
    """One Adaption Responses call. Returns the reply text plus usage; raises ProviderBusy/ProviderRejected.
    `model` overrides the routing (used by the model comparison script)."""
    s = get_settings()
    model = model or model_for(task)
    _check_budget()
    extra: dict[str, Any] = {"temperature": temperature} if temperature is not None else {}
    t0 = time.monotonic()

    def elapsed() -> int:
        return int((time.monotonic() - t0) * 1000)

    try:
        r = client().responses.create(model=model, instructions=instructions, input=input_text,
                                      max_output_tokens=max_output_tokens, timeout=timeout_s or s.llm_timeout_s,
                                      **CALL_OPTIONS, **extra)
    except (adaption.RateLimitError, adaption.APIConnectionError, adaption.InternalServerError) as exc:
        _log_call(task, model, None, False, type(exc).__name__, elapsed(), document_id, run_id)
        wait = _retry_after(exc)
        raise ProviderBusy(f"The AI provider is busy. Please retry in {wait} seconds.", wait) from exc
    except adaption.APIStatusError as exc:
        status = getattr(exc, "status_code", None)
        _log_call(task, model, None, False, f"{type(exc).__name__} {status}", elapsed(), document_id, run_id)
        if status == 402:
            raise ProviderRejected("Adaption refused the request: the organization may be out of credits.") from exc
        if status in (401, 403):
            raise ProviderRejected("Adaption refused the API key. Check ADAPTION_API_KEY.") from exc
        if status == 404:
            raise ProviderRejected(f"Adaption does not know the model {model!r}. Check ADAPTION_MODEL.") from exc
        raise ProviderRejected(f"Adaption rejected the request ({status}).") from exc

    usage = r.usage
    result = CallResult(
        text=_THINK.sub("", r.output_text or "").strip(),
        model=r.model,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        cost=usage.cost if usage else None,
        latency_ms=elapsed(),
    )
    ok = r.status == "completed" and bool(result.text)
    _add_spend(result.cost)
    _log_call(task, model, result, ok, None if ok else f"status {r.status}", result.latency_ms, document_id, run_id)
    if r.status in ("failed", "cancelled"):
        raise ProviderBusy("The AI provider could not finish the request. Please retry.", DEFAULT_RETRY_AFTER_S)
    if r.status == "incomplete" and max_output_tokens < MAX_OUTPUT_TOKENS_CAP:
        # Reasoning models spend part of the budget thinking; give the reply room once more.
        log.info("%s: reply cut off at %d output tokens; retrying with more room", task, max_output_tokens)
        return call_text(task, instructions, input_text, max_output_tokens=min(max_output_tokens * 2, MAX_OUTPUT_TOKENS_CAP),
                         temperature=temperature, document_id=document_id, run_id=run_id, model=model,
                         timeout_s=timeout_s)
    if not ok:
        raise BadModelOutput(f"{task}: reply incomplete (status {r.status}); it may need more output tokens")
    return result


def as_list(value: Any) -> Any:
    """Lenient list input for model replies: null → [], a lone string or object → [it].
    Small models often answer "gaps": "..." where the schema asks for a list."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, dict):
        return [value]
    return value


def parse_json_object(text: str) -> Any:
    """Parse a JSON object from a model reply, tolerating code fences and text around the object."""
    t = text.strip()
    fence = _FENCE.match(t)
    if fence:
        t = fence.group(1)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start >= 0 and end > start:
            return json.loads(t[start:end + 1])
        raise


def _problem(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        e = exc.errors()[0]
        where = ".".join(str(p) for p in e.get("loc", ()))
        return f"{where}: {e.get('msg')}" if where else str(e.get("msg"))
    return str(exc).splitlines()[0][:200]


def generate_json(task: str, instructions: str, prompt: str, model_cls: type[T], *,
                  max_output_tokens: int = 4096, temperature: float | None = 0.1,
                  document_id: str | None = None, run_id: str | None = None, model: str | None = None,
                  timeout_s: float | None = None) -> T:
    """Run one model call and return an instance of `model_cls` validated from the JSON reply.

    `task` names the call in the usage log ("extract", "rewrite", "answer", "verify", "check").
    One repair call is made if the first reply is not valid; then BadModelOutput is raised.
    """
    schema = json.dumps(model_cls.model_json_schema(), separators=(",", ":"))
    full = f"{instructions.strip()}\n\n{JSON_RULES}\nJSON schema:\n{schema}"
    kwargs = dict(max_output_tokens=max_output_tokens, temperature=temperature, document_id=document_id, run_id=run_id,
                  model=model, timeout_s=timeout_s)

    first = call_text(task, full, prompt, **kwargs)
    try:
        return model_cls.model_validate(parse_json_object(first.text))
    except (json.JSONDecodeError, ValidationError) as exc:
        problem = _problem(exc)
        log.info("%s: invalid JSON from model (%s); asking for a repair", task, problem)

    repair_prompt = (f"{prompt}\n\n---\nYour previous reply could not be used: {problem}\n"
                     f"Previous reply:\n{first.text[:6000]}\n\nReturn the corrected JSON object only.")
    second = call_text(f"{task}:repair", full, repair_prompt, **kwargs)
    try:
        return model_cls.model_validate(parse_json_object(second.text))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise BadModelOutput(f"{task}: the model reply was not valid JSON after one repair ({_problem(exc)})") from exc


def check_connection() -> dict[str, Any]:
    """One tiny call to confirm the key and stack work. Returns the model id, tokens and cost."""
    r = call_text("health", "You are a terse assistant.", "Reply with exactly one word: ready", max_output_tokens=1024)
    return {"model": r.model, "reply": r.text[:40], "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens, "cost": round(r.cost, 8) if r.cost is not None else None,
            "latency_ms": r.latency_ms}


def usage_summary() -> dict[str, Any]:
    """Totals from echo.llm_calls, for showing what Echo has spent."""
    rows = db.fetch_all(
        "select task, count(*) as calls, count(*) filter (where ok) as ok_calls,"
        " coalesce(sum(input_tokens),0) as input_tokens, coalesce(sum(output_tokens),0) as output_tokens,"
        " coalesce(sum(cost),0)::float as cost from llm_calls group by task order by task")
    return {
        "calls": sum(r["calls"] for r in rows),
        "input_tokens": sum(r["input_tokens"] for r in rows),
        "output_tokens": sum(r["output_tokens"] for r in rows),
        "cost": round(sum(r["cost"] for r in rows), 6),
        "by_task": rows,
    }
