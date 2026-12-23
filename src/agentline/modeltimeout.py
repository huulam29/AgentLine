"""How long a direct model call may take before agentline gives up on it.

Every HTTP call agentline makes to a model itself (the built-in Chat harness, the `llm` and
`anthropic` runners, so also triage, reviews and image transcripts on the built-in harness) has
a request timeout. Without one the SDKs wait 600 s, and a free model that never answers left the
Chat spinning for minutes.

- Default 60 s; `AGENTLINE_MODEL_TIMEOUT` (seconds, in the environment or the secrets file)
  changes it for everything; a node's `with: { timeout: ... }` changes it for that node.
- A model on this computer or the local network (Ollama, LM Studio) gets 600 s: loading it takes
  up to minutes, and it writes slowly without a graphics card.
- A timeout is the user's to handle (try again, pick another model): it is never an App report.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

ENV = "AGENTLINE_MODEL_TIMEOUT"
DEFAULT = 60.0
LOCAL = 600.0
_TIMEOUT_NAMES = {
    "APITimeoutError",  # openai, anthropic
    "TimeoutException",  # httpx
    "ReadTimeout",
    "ConnectTimeout",
    "WriteTimeout",
    "PoolTimeout",
}


def is_own_server(base_url: object) -> bool:
    """A model server on this computer or the local network."""
    try:
        host = (urlsplit(str(base_url or "")).hostname or "").lower()
    except ValueError:
        return False
    if host == "localhost" or host.endswith((".localhost", ".local")):
        return True
    try:
        return ipaddress.ip_address(host).is_private  # loopback included
    except ValueError:
        return False


def model_timeout(params: Mapping[str, Any] | None = None) -> float:
    """Seconds for one model request: `params["timeout"]`, else $AGENTLINE_MODEL_TIMEOUT,
    else 600 for a server of the user's own (`params["base_url"]`), else 60."""
    for raw in ((params or {}).get("timeout"), os.environ.get(ENV)):
        try:
            value = float(raw) if raw not in (None, "") else 0.0
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return LOCAL if is_own_server((params or {}).get("base_url")) else DEFAULT


def timeout_message(seconds: float, where: str = "Chat uses") -> str:
    return (
        f"The model didn't answer within {seconds:g} s. Try again or pick another model in {where}."
    )


def is_timeout(exc: BaseException | None) -> bool:
    """A request timeout anywhere in the exception's cause chain."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError, socket.timeout)):
            return True
        if any(c.__name__ in _TIMEOUT_NAMES for c in type(exc).__mro__):
            return True
        reason = getattr(exc, "reason", None)  # urllib.error.URLError(reason=timeout(...))
        if isinstance(reason, BaseException) and is_timeout(reason):
            return True
        exc = exc.__cause__ or exc.__context__
    return False
