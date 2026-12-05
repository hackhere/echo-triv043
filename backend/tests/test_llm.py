"""B2 · Adaption gateway, tested with a fake client (no network, no credits)."""
from types import SimpleNamespace

import adaption
import httpx
import pytest
from pydantic import BaseModel

from core import db, llm

REQ = httpx.Request("POST", "https://api.prod.adaptionlabs.ai/api/v1/responses")


class Out(BaseModel):
    summary: str
    count: int


def reply(text, status="completed"):
    return SimpleNamespace(status=status, output_text=text, model="glm-5.3-flash",
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20, cost=0.00004))


class FakeClient:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture()
def fake(monkeypatch):
    def install(*outcomes):
        client = FakeClient(*outcomes)
        monkeypatch.setattr(llm, "_client", client)
        return client
    monkeypatch.setattr(db, "pool_open", lambda: False)
    return install


def status_error(cls, code, headers=None):
    return cls("error", response=httpx.Response(code, headers=headers or {}, request=REQ), body=None)


def test_valid_json_and_call_options(fake):
    client = fake(reply('{"summary": "ok", "count": 2}'))
    out = llm.generate_json("extract", "Extract things.", "some text", Out)
    assert out == Out(summary="ok", count=2)
    call = client.calls[0]
    assert call["model"] == "stack/test-stack"
    assert call["tools"] == [] and call["agentic_memory"] is False and call["self_improvement"] is False
    assert call["store"] is False
    assert "JSON schema" in call["instructions"] and '"count"' in call["instructions"]


def test_fenced_or_wrapped_json_is_accepted(fake):
    fake(reply('```json\n{"summary": "a", "count": 1}\n```'))
    assert llm.generate_json("t", "i", "p", Out).count == 1
    fake(reply('Here you go: {"summary": "b", "count": 3} Hope that helps.'))
    assert llm.generate_json("t", "i", "p", Out).summary == "b"
    fake(reply('<think>let me think</think>{"summary": "c", "count": 4}'))
    assert llm.generate_json("t", "i", "p", Out).count == 4


def test_one_repair_then_success(fake):
    client = fake(reply('{"summary": "x"}'), reply('{"summary": "x", "count": 5}'))
    assert llm.generate_json("extract", "i", "the prompt", Out).count == 5
    assert len(client.calls) == 2
    assert "count" in client.calls[1]["input"] and "the prompt" in client.calls[1]["input"]


def test_two_bad_replies_raise(fake):
    fake(reply("not json at all"), reply('{"summary": 1}'))
    with pytest.raises(llm.BadModelOutput):
        llm.generate_json("extract", "i", "p", Out)


def test_rate_limit_becomes_provider_busy_with_retry_after(fake):
    fake(status_error(adaption.RateLimitError, 429, {"retry-after": "12"}))
    with pytest.raises(llm.ProviderBusy) as err:
        llm.call_text("answer", "i", "p")
    assert err.value.retry_after_s == 12


def test_timeouts_and_outages_are_busy(fake):
    fake(adaption.APITimeoutError(request=REQ))
    with pytest.raises(llm.ProviderBusy):
        llm.call_text("answer", "i", "p")
    fake(status_error(adaption.InternalServerError, 502))
    with pytest.raises(llm.ProviderBusy):
        llm.call_text("answer", "i", "p")
    fake(reply("", status="failed"))
    with pytest.raises(llm.ProviderBusy):
        llm.call_text("answer", "i", "p")


def test_config_problems_are_rejected_with_clear_messages(fake):
    fake(status_error(adaption.AuthenticationError, 401))
    with pytest.raises(llm.ProviderRejected, match="API key"):
        llm.call_text("t", "i", "p")
    fake(status_error(adaption.NotFoundError, 404))
    with pytest.raises(llm.ProviderRejected, match="ADAPTION_MODEL"):
        llm.call_text("t", "i", "p")
    fake(status_error(adaption.APIStatusError, 402))
    with pytest.raises(llm.ProviderRejected, match="credits"):
        llm.call_text("t", "i", "p")


def test_incomplete_reply_gets_more_room_once_then_fails(fake):
    client = fake(reply('{"summary": "cut', status="incomplete"), reply("done"))
    assert llm.call_text("extract", "i", "p", max_output_tokens=1000).text == "done"
    assert [c["max_output_tokens"] for c in client.calls] == [1000, 2000]
    fake(*[reply("", status="incomplete")] * 6)
    with pytest.raises(llm.BadModelOutput, match="incomplete"):
        llm.call_text("extract", "i", "p", max_output_tokens=4000)


def test_every_call_is_logged(fake, monkeypatch):
    rows = []
    monkeypatch.setattr(db, "pool_open", lambda: True)
    monkeypatch.setattr(db, "execute", lambda sql, params: rows.append(params) or 1)
    monkeypatch.setattr(llm, "_spent", 0.0)  # spend already known: the budget check reads nothing
    fake(reply('{"summary": "ok", "count": 1}'), status_error(adaption.RateLimitError, 429))
    llm.generate_json("extract", "i", "p", Out, document_id="D04")
    with pytest.raises(llm.ProviderBusy):
        llm.call_text("answer", "i", "p", run_id="run_1")
    (task, model, resp_model, tin, tout, cost, _lat, ok, err, doc, run), second = rows
    assert (task, model, resp_model, tin, tout, cost, ok, err, doc) == (
        "extract", "stack/test-stack", "glm-5.3-flash", 100, 20, 0.00004, True, None, "D04")
    assert second[0] == "answer" and second[7] is False and "RateLimitError" in second[8] and second[10] == "run_1"


def test_per_task_model_routing(fake, monkeypatch):
    from core.config import Settings
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(adaption_model="stack/fast", task_models={"verify": "stack/smart"}))
    client = fake(reply("a"), reply("b"), reply("c"))
    llm.call_text("rewrite", "i", "p")
    llm.call_text("verify", "i", "p")
    llm.call_text("verify:repair", "i", "p")
    assert [c["model"] for c in client.calls] == ["stack/fast", "stack/smart", "stack/smart"]


def test_budget_cap_stops_calls(fake, monkeypatch):
    client = fake(reply("never"))
    monkeypatch.setattr(db, "pool_open", lambda: True)
    monkeypatch.setattr(db, "fetch_one", lambda *a, **k: {"spent": 25.5})
    monkeypatch.setattr(llm, "_spent", None)
    with pytest.raises(llm.ProviderRejected, match="budget"):
        llm.call_text("answer", "i", "p")
    assert client.calls == [], "no call is made once the budget is used up"


def test_lenient_lists_in_model_replies():
    from typing import Annotated

    from pydantic import BeforeValidator

    class Reply(BaseModel):
        gaps: Annotated[list[str], BeforeValidator(llm.as_list)] = []

    assert Reply.model_validate({"gaps": "Nothing about leave."}).gaps == ["Nothing about leave."]
    assert Reply.model_validate({"gaps": None}).gaps == []
    assert Reply.model_validate({"gaps": "  "}).gaps == []
    assert Reply.model_validate({"gaps": ["a", "b"]}).gaps == ["a", "b"]
