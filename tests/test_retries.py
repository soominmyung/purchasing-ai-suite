"""
Calling a model provider again after a wait (services/retries.py): which errors are waited for, for
how long, and how often.
"""
from types import SimpleNamespace

import anthropic
import httpx
import openai
import pytest

from services import agents, quality_checks as qc, retries


@pytest.fixture
def waited(monkeypatch):
    seconds = []
    monkeypatch.setattr(retries, "time", SimpleNamespace(sleep=seconds.append))
    monkeypatch.setattr(retries, "random", SimpleNamespace(uniform=lambda low, high: 0))
    return seconds


def refusal(library, status=429, code=None, headers=None):
    response = httpx.Response(status, headers=headers, request=httpx.Request("POST", "https://example.com"))
    error = {429: library.RateLimitError, 401: library.AuthenticationError}[status]
    return error("refused", response=response, body={"code": code} if code else None)


def failing(*errors):
    """A call that raises each error in turn, then answers."""
    left = list(errors)

    def call():
        if left:
            raise left.pop(0)
        return "answer"
    return call


@pytest.mark.parametrize("library", [openai, anthropic])
def test_a_call_refused_for_now_is_made_again_after_a_wait(waited, library):
    assert retries.with_waits(failing(refusal(library), refusal(library))) == "answer"
    assert waited == [5, 15]


@pytest.mark.parametrize("library", [openai, anthropic])
def test_a_call_whose_connection_dropped_is_made_again_after_a_wait(waited, library):
    dropped = library.APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    assert retries.with_waits(failing(dropped)) == "answer"
    assert waited == [5]


def test_the_wait_is_the_one_the_provider_asks_for_up_to_a_minute(waited):
    errors = [refusal(anthropic, headers={"retry-after": s}) for s in ("12", "900")]
    assert retries.with_waits(failing(*errors)) == "answer"
    assert waited == [12, 60]


def test_a_refusal_after_the_last_wait_is_raised(waited):
    with pytest.raises(openai.RateLimitError):
        retries.with_waits(failing(*[refusal(openai)] * 4))
    assert waited == [5, 15, 30]


@pytest.mark.parametrize("error", [refusal(openai, code="insufficient_quota"), refusal(openai, status=401),
                                   openai.APITimeoutError(httpx.Request("POST", "https://example.com")),
                                   ValueError("not from the provider")])
def test_an_error_that_waiting_does_not_lift_is_raised_at_once(waited, error):
    with pytest.raises(type(error)):
        retries.with_waits(failing(error))
    assert waited == []


def test_the_agents_and_the_judge_wait(waited, monkeypatch):
    answers = {"email": failing(refusal(openai)), "judge": failing(refusal(anthropic))}
    monkeypatch.setattr(agents, "_llm", lambda *a: SimpleNamespace(invoke=lambda messages: answers["email"]()))
    assert agents.run_email_draft_agent({}) == "answer"
    usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
    monkeypatch.setitem(qc.PROVIDERS, "anthropic", lambda *a, **k: (answers["judge"](), usage))
    assert qc._judge_call("anthropic", "m", "s", "u")["output"] == "answer"
    assert waited == [5, 5]
