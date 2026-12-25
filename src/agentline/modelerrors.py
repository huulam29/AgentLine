"""What an AI provider's error means for the person, and what to do about it.

The runners raise `model API <status> at <url>: <body>` (or `anthropic API <status>: <body>`,
`... API unreachable ...`). `explain` turns that into a sentence, a fix and a place to go. The
links are ours, never one from the provider's text.
"""

from __future__ import annotations

import re

_STATUS = re.compile(r"\b(?:model|anthropic) API (\d{3})\b")
_UNREACHABLE = re.compile(r"\b(?:model|anthropic) API unreachable\b|model server can't be reached")
# no credit left comes as 402, or as 400 / 429 with one of these in the body
_NO_CREDIT = re.compile(
    r"insufficient[ _](?:credit|quota|funds)|credit balance is too low|out of credit", re.I
)
_LOCAL = re.compile(r"://(?:localhost|127\.0\.0\.1|\[::1\])[:/]")
_PROVIDERS = (  # (hint in the text, name, where to add credit)
    ("openrouter", "OpenRouter", "https://openrouter.ai/settings/credits"),
    ("anthropic", "Anthropic", "https://platform.claude.com/spending/billing"),
    ("openai.com", "OpenAI", "https://platform.openai.com/settings/organization/billing"),
)
MODELS_PAGE = "#/settings?tab=models"


# more text than the model can take: OpenAI, OpenRouter and compatible servers, Anthropic,
# llama.cpp, Claude Code
_TOO_LONG = re.compile(
    r"context_length_exceeded|maximum context length|prompt is too long|request_too_large"
    r"|exceeds? the (?:available )?context|input is too long",
    re.I,
)
_CUT_ANSWER = re.compile(r"the AI's answer was cut off at its length limit \((\d+) tokens")
_MODEL_CALL = re.compile(r"\b(?:(?:model|anthropic) API|claude-code)\b")


def too_long(error: str) -> bool:
    return bool(_TOO_LONG.search(error))


CUT_TEXT = "read only a part of the text"  # runners.llm.CUT


def fix_for_cut(where: str) -> str:
    return (
        "Make its context length larger (in Ollama: Settings, Context length), or choose another"
        f" model {where}."
    )


def out_of_credit(status: int, body: str) -> bool:
    return status == 402 or (status in (400, 403, 429) and bool(_NO_CREDIT.search(body)))


def for_chat(error: str, base_url: str = "") -> str | None:
    """The same for a message in the Chat, in one text; `base_url` names the provider when the
    error doesn't."""
    known = explain(f"{error} at {base_url}/" if base_url else error)
    if known is None:
        return None
    if too_long(error):
        return (
            "This conversation is too long for the AI model the Chat uses. Start a new chat, or"
            " choose a model that can read more at the top of the Chat."
        )
    if CUT_TEXT in error:  # what didn't fit is mostly the Chat's own instructions
        return (
            "The AI program on this computer has too little room for the Chat: it read only a part"
            f" of what the Chat needs. {fix_for_cut('at the top of the Chat')} Then send your"
            f" message again. How to do it in Ollama: {known['link']}"
        )
    fix = known["fix"].replace("try the step again", "send your message again")
    if "Choose another model" in fix:
        fix = "It may have been retired. Choose another model at the top of the Chat."
    return f"{known['summary'].replace('this step uses', 'the Chat uses')} {fix}"


def explain(error: str) -> dict[str, str] | None:
    """`{summary, fix, link?, link_label?}` for an error of the AI provider, else None."""
    text = " ".join((error or "").split())
    if too_long(text) and _MODEL_CALL.search(text):
        return {
            "summary": "The text is too long for the AI model this step uses.",
            "fix": "Start again with a shorter text or a part of it, or choose a model that can"
            " read more for this step.",
            "link": MODELS_PAGE,
            "link_label": "Open Settings > Models",
        }
    if m := _CUT_ANSWER.search(text):
        return {
            "summary": "The AI's answer is longer than this step allows, so it was cut off.",
            "fix": "Start again with a shorter text or a part of it, or ask for a shorter answer in"
            f" the step's instructions. The limit is max_tokens in the YAML tab (here {m[1]}).",
        }
    if CUT_TEXT in text:
        return {
            "summary": "The text is too long for the AI program on this computer: it read only a"
            " part of it.",
            "fix": f"{fix_for_cut('for this step')} Then try the step again.",
            "link": "https://docs.ollama.com/context-length",
            "link_label": "How to do it in Ollama",
        }
    m = _STATUS.search(text)
    low = text.lower()
    who, credit = "The AI provider", ""
    for hint, name, link in _PROVIDERS:
        if hint in low:
            who, credit = name, link
            break
    if m is None:
        if not _UNREACHABLE.search(text):
            return None
        if _LOCAL.search(text):
            return {
                "summary": "The AI program on this computer isn't answering.",
                "fix": "Start it (for example Ollama), then try the step again.",
            }
        return {
            "summary": f"{who} couldn't be reached.",
            "fix": "Check your internet connection, then try the step again.",
        }
    status = int(m.group(1))
    if out_of_credit(status, text):
        where = who if credit else "the AI provider"
        out = {
            "summary": f"Your account at {where} has no credit left.",
            "fix": "Add credit there, then try the step again. Nothing you typed is lost.",
        }
        return {**out, "link": credit, "link_label": f"Add credit at {who}"} if credit else out
    models = {"link": MODELS_PAGE, "link_label": "Open Settings > Models"}
    if status in (401, 403):
        return {
            "summary": f"{who} refused the key (HTTP {status}).",
            "fix": "Check the key under Settings → Models (the source's menu, Change key): it may"
            " be wrong or expired. Then try the step again.",
            **models,
        }
    if status == 404:
        return {
            "summary": f"{who} doesn't have the model this step uses.",
            "fix": "It may have been retired. Choose another model for the step in the pipeline,"
            " or under Settings → Models.",
            **models,
        }
    if status == 429:
        return {
            "summary": f"{who} is getting too many requests, or your account reached a limit.",
            "fix": "Wait a few minutes, then try the step again. Free models have low limits.",
        }
    if status == 408 or status >= 500:
        return {
            "summary": f"{who} had a problem on its side.",
            "fix": "Wait a few minutes, then try the step again.",
        }
    return None
