"""`agentline serve --open`: the browser gets the page, signed in, and never the token itself."""

from __future__ import annotations

import stat
import sys
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from agentline.cli.openpage import OpenPage, page_url


def test_the_token_goes_through_a_private_file_that_is_removed() -> None:
    got: list[str] = []
    page = OpenPage("http://127.0.0.1:8080", "s3cret", lambda u: not got.append(u))
    assert page.open()
    (url,) = got
    assert url.startswith("file:") and "s3cret" not in url
    path = Path(url2pathname(urlsplit(url).path))
    assert "http://127.0.0.1:8080/#token=s3cret" in path.read_text(encoding="utf-8")
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    page.close()
    assert not path.exists()
    page.close()


def test_without_a_token_the_address_itself_is_opened() -> None:
    got: list[str] = []
    page = OpenPage("http://0.0.0.0:8080", None, lambda u: not got.append(u))
    assert page.open() and got == ["http://127.0.0.1:8080/"]
    assert page.path is None


def test_addresses() -> None:
    assert page_url("http://[::]:9000", None) == "http://127.0.0.1:9000/"
    assert page_url("http://[::1]:9000", "t") == "http://[::1]:9000/#token=t"


def test_no_browser_is_not_an_error() -> None:
    def none(_: str) -> bool:
        raise webbrowser.Error("could not locate runnable browser")

    assert OpenPage("http://127.0.0.1:1", None, none).open() is False
