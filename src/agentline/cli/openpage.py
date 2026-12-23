"""`agentline serve --open`: the page opens in the browser, signed in.

Other people on the computer can see the arguments of every program, so the sign-in address is
never one: the browser gets a small file that only this person can read, which leads to it."""

from __future__ import annotations

import html
import json
import os
import tempfile
import webbrowser
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

_ANY = {"0.0.0.0", "::"}  # "every address of this computer": nothing a browser can open

_PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="referrer" content="no-referrer">
<title>Opening Agentline</title>
<p>Opening Agentline… If nothing happens, <a href="{href}">open it here</a>.</p>
<script>location.replace({url});</script>
"""


def page_url(address: str, token: str | None) -> str:
    parts = urlsplit(address)
    if parts.hostname in _ANY:
        address = f"{parts.scheme}://127.0.0.1:{parts.port}"
    return f"{address}/#token={token}" if token else f"{address}/"


class OpenPage:
    """`open()` once the engine answers; `close()` removes the file."""

    def __init__(
        self, address: str, token: str | None, browser: Callable[[str], bool] | None = None
    ) -> None:
        self.url = page_url(address, token)
        self.secret = bool(token)
        self.browser = browser or webbrowser.open
        self.path: Path | None = None

    def open(self) -> bool:
        """False: there is no browser to open (a server without a screen)."""
        try:
            return bool(self.browser(self._target()))
        except (OSError, webbrowser.Error):
            return False

    def _target(self) -> str:
        if not self.secret:
            return self.url
        fd, name = tempfile.mkstemp(prefix="agentline-", suffix=".html")  # mode 0600
        self.path = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(_PAGE.format(href=html.escape(self.url), url=json.dumps(self.url)))
        return self.path.as_uri()

    def close(self) -> None:
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            self.path = None
