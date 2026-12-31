"""
Waiting, then calling again, when a model provider refuses a call because the account's limit per
minute is reached, or when the connection to it drops. Several suppliers run at once, so either
would otherwise stop all of them together. Used for every agent's and judge's call.
"""
import random
import time
from typing import Any, Callable

import anthropic
import openai

WAITS = (5.0, 15.0, 30.0)  # seconds before each further try, unless the provider says how long
LONGEST_WAIT = 60.0


def _passes_with_time(error: Exception) -> bool:
    """A refusal that time alone lifts (HTTP 429), or a connection that failed. Not an account out
    of credit, refused with the same status, nor a call that ran out of time (config.py,
    llm_timeout_seconds and judge_timeout_seconds), which has its own retry."""
    if isinstance(error, (openai.APIConnectionError, anthropic.APIConnectionError)):
        return not isinstance(error, (openai.APITimeoutError, anthropic.APITimeoutError))
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    return status == 429 and getattr(error, "code", None) != "insufficient_quota"


def _asked_wait(error: Exception) -> float | None:
    """The seconds the provider asks to wait (its Retry-After header), when it says."""
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    try:
        return min(max(float(headers.get("retry-after")), 0.0), LONGEST_WAIT)
    except (TypeError, ValueError):
        return None


def with_waits(call: Callable[[], Any]) -> Any:
    """The call's result, made again after a wait while what stops it passes with time. Any other
    error, and one still there after the last wait, is raised as it is."""
    for wait in WAITS:
        try:
            return call()
        except Exception as e:
            if not _passes_with_time(e):
                raise
            asked = _asked_wait(e)
            # a little apart, so that suppliers stopped together do not all call again together
            time.sleep((wait if asked is None else asked) + random.uniform(0, 2))
    return call()
