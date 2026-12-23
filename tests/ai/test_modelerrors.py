"""An AI provider's errors in plain words, with the right next step."""

from __future__ import annotations

import pytest

from agentline.modelerrors import explain, for_chat, out_of_credit

ROUTER = "https://openrouter.ai/api/v1"
OPENAI = "https://api.openai.com/v1"
AT = "model API {} at https://openrouter.ai/api/v1/chat/completions: {}"


@pytest.mark.parametrize(
    ("error", "summary", "link"),
    [
        (AT.format(402, "Insufficient credits"), "OpenRouter has no credit", "openrouter.ai"),
        ("anthropic API 400: credit balance is too low", "Anthropic has no credit", "claude.com"),
        (f"model API 429 at {OPENAI}: insufficient_quota", "OpenAI has no credit", "openai.com"),
        ("model API 402 at https://llm.example.com/v1: pay", "the AI provider has no credit", None),
        (AT.format(401, "no"), "OpenRouter refused the key", "#/settings"),
        (AT.format(404, "no such model"), "doesn't have the model", "#/settings"),
        (AT.format(429, "slow down"), "too many requests", None),
        (AT.format(503, "overloaded"), "problem on its side", None),
        (f"model API unreachable at {ROUTER}: [Errno 8]", "OpenRouter couldn't be reached", None),
        ("model API unreachable at http://localhost:11434/v1: refused", "isn't answering", None),
    ],
)  # fmt: skip
def test_each_kind_of_error(error: str, summary: str, link: str | None) -> None:
    got = explain(f"PermanentError: {error}")
    assert got is not None and summary in got["summary"], got
    assert (link in got["link"]) if link else "link" not in got


def test_links_are_ours_and_other_errors_are_left_alone() -> None:
    got = explain(AT.format(402, "Pay at https://evil.example/openai.com"))
    assert got is not None and got["link"].startswith("https://openrouter.ai/")
    assert explain("ValueError: the plan has no steps") is None
    assert explain("GET https://api.github.com -> HTTP 401") is None
    assert explain(AT.format(400, "bad schema")) is None
    assert explain("") is None


def test_no_credit_is_not_tried_again() -> None:
    assert out_of_credit(429, '{"code": "insufficient_quota"}') and out_of_credit(402, "")
    assert not out_of_credit(429, "rate limited") and not out_of_credit(500, "insufficient funds")


def test_in_the_chat_the_provider_comes_from_its_address() -> None:
    got = for_chat("model API 402: the account is out of credit ()", ROUTER)
    assert got == (
        "Your account at OpenRouter has no credit left. Add credit there, then send your message"
        " again. Nothing you typed is lost."
    )
    gone = for_chat("model API 404: the model or URL wasn't found ()", ROUTER)
    assert gone and "the Chat uses" in gone and "at the top of the Chat" in gone
    assert for_chat("the plan has no steps", ROUTER) is None


@pytest.mark.parametrize(
    "error",
    [
        AT.format(400, "This endpoint's maximum context length is 128000 tokens. However, you"),
        AT.format(400, '{"code": "context_length_exceeded"}'),
        "anthropic API 400: prompt is too long: 212000 tokens > 200000 maximum",
        "anthropic API 413: request_too_large",
        "claude-code runner: claude reported an error: Prompt is too long",
    ],
)
def test_a_text_the_model_cannot_take(error: str) -> None:
    got = explain(f"PermanentError: {error}")
    assert got is not None and "too long for the AI model" in got["summary"]
    assert "Start a new chat" in (for_chat(error) or "")


def test_too_long_elsewhere_is_not_about_a_model() -> None:
    assert explain("ValueError: input is too long for the form") is None
