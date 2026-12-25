"""Test a Jira, GitHub or email connection before or after saving it (phase 71, the "Needs
setup" Fix form). `values` are typed but not saved yet; they win over the saved ones
(environment and secrets file) for this test only and are never stored or logged."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from agentline.errors import AgentlineError
from agentline.integrations.http import ApiError, MissingCredentials
from agentline.secrets import read_secrets

KINDS = ("jira", "github", "email")


def _env(values: Mapping[str, str] | None) -> dict[str, str]:
    env = {**read_secrets(), **os.environ}
    for k, v in (values or {}).items():
        if isinstance(v, str) and v.strip():
            env[k] = v.strip()
    return env


def _jira(env: Mapping[str, str]) -> dict[str, Any]:
    from agentline.integrations.jira import JiraClient

    url = env.get("JIRA_BASE_URL", "")
    if url and not url.startswith(("https://", "http://")):
        return {"ok": False, "error": "The Jira site address must start with https://."}
    try:
        me = JiraClient.from_env(env).myself()
    except MissingCredentials:
        return {
            "ok": False,
            "error": "Jira needs the site address, your account email and an API token.",
        }
    except ApiError as e:
        hint = {
            401: "Jira didn't accept the email and API token. Check both, or make a new token.",
            403: "Jira refused the request. The account may not have access to this site.",
            404: "Jira wasn't found at that address. Check the site address.",
        }.get(e.status or 0)
        return {"ok": False, "error": hint or f"Couldn't reach Jira: {e}"}
    name = me.get("displayName") or me.get("emailAddress") or "your account"
    return {"ok": True, "message": f"Connected to Jira as {name}."}


def _github(env: Mapping[str, str]) -> dict[str, Any]:
    from agentline.integrations.github import DEFAULT_API_URL, GitHubClient

    try:
        client = GitHubClient(
            env.get("GITHUB_TOKEN", ""), env.get("GITHUB_API_URL") or DEFAULT_API_URL
        )
        me = client.http.request("GET", "/user").data or {}
    except MissingCredentials:
        return {"ok": False, "error": "Paste a GitHub token first."}
    except ApiError as e:
        hint = {401: "GitHub didn't accept the token. Paste a new one."}.get(e.status or 0)
        return {"ok": False, "error": hint or f"Couldn't reach GitHub: {e}"}
    return {"ok": True, "message": f"Connected to GitHub as {me.get('login') or 'your account'}."}


def _email(env: Mapping[str, str]) -> dict[str, Any]:
    from agentline.integrations.email import MailAccount

    try:
        account = MailAccount.from_env(env)
        with account.connect():
            pass
    except AgentlineError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "message": f"Signed in to {account.host}. No email was sent."}


def test(kind: str, values: Mapping[str, str] | None = None) -> dict[str, Any]:
    """`{ok, message}` or `{ok: false, error}` (plain sentences)."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    env = _env(values)
    return {"jira": _jira, "github": _github, "email": _email}[kind](env)
