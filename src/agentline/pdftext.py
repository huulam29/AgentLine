"""The text of a PDF (spec 024). `read_pdf(data)` -> `PdfText(text, pages, read)`.

PDFs come from strangers and the format is large, so the parsing (pypdf, `server` extra) happens in
a process of its own: this file run as a script. It gets the bytes and nothing else (no keys in its
environment), has bounds on time, memory and output, and is ended when it takes too long. A file
that can't be read raises `PdfProblem` with a plain sentence.

At module level this file imports the standard library only: the child is started by path, so that
it doesn't load the rest of agentline.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass

MAX_PAGES = 300
MAX_CHARS = 200_000
TIMEOUT = 30.0
MAX_MEMORY = 1_500_000_000
_ENV = ("PATH", "HOME", "TMPDIR", "LANG", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "WINDIR")
_COPY = "Open it, copy the text and paste it in the box"

NOT_HERE = f"PDF files can't be read here yet. {_COPY}, or save it as a Word or text file."
_WHY = {
    "password": f"This PDF is protected with a password. {_COPY}.",
    "pictures": "This PDF holds pictures of its pages, not text, so there is nothing to read."
    " Type or paste the text you want to use.",
    "slow": f"This PDF takes too long to read. {_COPY}.",
    "broken": f"This PDF is damaged or can't be read here. {_COPY}.",
}


class PdfProblem(Exception):
    """A PDF that can't be read, as a sentence for the person who added it."""


@dataclass
class PdfText:
    text: str
    pages: int
    read: int  # pages read: fewer than `pages` when it was cut

    @property
    def note(self) -> str | None:
        if self.read < self.pages:
            return (
                f"The PDF is long: only its first {self.read:,} of {self.pages:,} pages were read."
            )
        return None


def available() -> bool:
    return importlib.util.find_spec("pypdf") is not None


def read_pdf(data: bytes, timeout: float = TIMEOUT) -> PdfText:
    if not available():
        raise PdfProblem(NOT_HERE)
    env = {k: os.environ[k] for k in _ENV if k in os.environ}
    child = subprocess.Popen(
        [sys.executable, "-I", os.path.abspath(__file__)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    try:
        out, _ = child.communicate(data, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PdfProblem(_WHY["slow"]) from None
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
    try:
        got = json.loads(out)
        if why := got.get("problem"):
            raise PdfProblem(_WHY.get(why, _WHY["broken"]))
        return PdfText(str(got["text"]), int(got["pages"]), int(got["read"]))
    except (ValueError, KeyError, TypeError, AttributeError):  # it crashed or was ended
        raise PdfProblem(_WHY["broken"]) from None


# Letters a PDF's font stores as look-alikes: joined ones (one sign for "fi") and Chinese radicals.
_ALIKE = {
    c: unicodedata.normalize("NFKC", chr(c))
    for c in (*range(0xFB00, 0xFB07), *range(0x2F00, 0x2FD6))
}


# -- the child ----------------------------------------------------------------------------------
def tidy(page: str) -> str:
    """A page's text: single spaces, and a word split over two lines in one piece."""
    lines = [" ".join(x.split()) for x in page.replace("\x00", "").translate(_ALIKE).splitlines()]
    text = "\n".join(lines).replace("\u00ad\n", "")
    text = re.sub(r"(?<=[^\W\d_]{2})-\n(?=[^\W\d_A-Z]{2})", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _limit() -> None:
    with contextlib.suppress(Exception):  # not on Windows; macOS has no memory limit
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (int(TIMEOUT) + 5, int(TIMEOUT) + 5))
        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))


def parse(data: bytes) -> dict[str, object]:
    import io
    import logging

    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    logging.disable(logging.CRITICAL)
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):  # often only printing is restricted
            return {"problem": "password"}
        total = len(reader.pages)
    except DependencyError:
        return {"problem": "password"}
    out: list[str] = []
    size = read = failed = 0
    for i in range(min(total, MAX_PAGES)):
        try:
            text = tidy(reader.pages[i].extract_text() or "")
        except Exception:  # one odd page doesn't lose the others
            text, failed = "", failed + 1
        read += 1
        if text:
            out.append(text)
            size += len(text)
        if size > MAX_CHARS:
            break
    if not out:
        return {"problem": "broken" if failed or not total else "pictures"}
    return {"text": "\n\n".join(out)[: MAX_CHARS + 100], "pages": total, "read": read}


def main() -> None:
    data = sys.stdin.buffer.read()
    _limit()
    try:
        got = parse(data)
    except Exception:
        got = {"problem": "broken"}
    sys.stdout.buffer.write(json.dumps(got).encode())


if __name__ == "__main__":
    main()
