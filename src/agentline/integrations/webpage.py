"""Read a public web page or news feed as text, for `web.read`. Standard library only.

The address can come from a run's input or from what an AI wrote, so this can't be used to look
at the computer it runs on or its network: every address a name resolves to must be public, the
connection goes to the address that was checked (not to a second lookup), and each redirect is
checked the same way. `allow_local=True` (written in the pipeline file) turns that off.
"""

from __future__ import annotations

import contextlib
import html.parser
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

from agentline import pdftext
from agentline.errors import AgentlineError, PermanentError

MAX_BYTES = 3_000_000
MAX_PDF_BYTES = 10_000_000
MAX_REDIRECTS = 5
MAX_ITEMS = 50
TIMEOUT = 20.0
WHY = {
    401: "asks for a sign-in",
    403: "refused",
    404: "has no such page",
    410: "removed the page",
}
USER_AGENT = "agentline (reads one page on a person's request)"
SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "form",
        "iframe", "button", "select"}  # fmt: skip
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "tr", "table", "br", "hr",
         "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "header", "figure",
         "figcaption", "dt", "dd"}  # fmt: skip


class PageError(PermanentError):
    """Reading it again won't help."""


class PageRetry(AgentlineError):
    """The site didn't answer this time."""


# IPv6 addresses with an IPv4 one inside, which Python judges by the outside: IPv4 written as
# IPv6, and what an IPv6-only network makes of a site that only has IPv4 (NAT64)
_HOLDS_IPV4 = [ipaddress.IPv6Network(n) for n in ("::/96", "64:ff9b::/96")]


def _public(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(a, ipaddress.IPv6Address):
        if a.is_site_local:
            return False
        if any(a in n for n in _HOLDS_IPV4):
            a = ipaddress.IPv4Address(int(a) & 0xFFFFFFFF)
        else:
            a = a.ipv4_mapped or a.sixtofour or a
    return a.is_global and not a.is_multicast


def _connect(allow_local: bool) -> Any:
    def create(address: tuple[str, int], timeout: Any = TIMEOUT, source_address: Any = None) -> Any:
        host, port = address
        try:
            found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            raise PageRetry(f"Couldn't find the site {host}.") from None
        if not allow_local and not all(_public(str(f[4][0])) for f in found):
            raise PageError(f"{host} is on this computer or its network: not opened.")
        last: OSError | None = None
        for family, kind, proto, _, where in found:
            sock = socket.socket(family, kind, proto)
            try:
                sock.settimeout(timeout)
                sock.connect(where)
                return sock
            except OSError as e:
                sock.close()
                last = e
        raise last or OSError("no address")

    return create


def _get(url: str, allow_local: bool, deadline: float) -> tuple[str, str, bytes]:
    """(final address, content type, body)."""
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise PageError(f"{url[:200]!r} isn't a web address (it should start with https://).")
        if parts.username or parts.password:
            raise PageError("A web address with a user name or password in it isn't opened.")
        try:
            port = parts.port
        except ValueError:
            raise PageError(f"{url[:200]!r} isn't a web address.") from None
        conn: http.client.HTTPConnection
        if parts.scheme == "https":
            conn = http.client.HTTPSConnection(
                parts.hostname, port, timeout=TIMEOUT, context=ssl.create_default_context()
            )
        else:
            conn = http.client.HTTPConnection(parts.hostname, port, timeout=TIMEOUT)
        # a server that sends its headers a byte at a time never runs into the socket's own timeout
        late = threading.Timer(max(0.1, deadline - time.monotonic()), _hang_up, (conn,))
        late.daemon = True
        conn._create_connection = _connect(allow_local)  # type: ignore[attr-defined]
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        late.start()
        try:
            conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept": "*/*",
                                               "Accept-Encoding": "identity"})  # fmt: skip
            r = conn.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                url = urljoin(url, str(r.getheader("Location")))
                continue
            if r.status == 429 or r.status >= 500:
                raise PageRetry(f"{parts.hostname} answered with an error ({r.status}).")
            if r.status >= 400:
                why = WHY.get(r.status, f"answered {r.status}")
                raise PageError(f"{parts.hostname} {why}: {url[:200]}")
            pdf = "application/pdf" in str(r.getheader("Content-Type") or "").lower()
            limit = MAX_PDF_BYTES if pdf else MAX_BYTES
            body = b""
            while len(body) < limit:
                if time.monotonic() > deadline:
                    raise PageRetry(f"{parts.hostname} took too long to answer.")
                chunk = r.read1(65536)
                if not chunk:
                    break
                body += chunk
            return url, str(r.getheader("Content-Type") or ""), body[:limit]
        except (OSError, http.client.HTTPException) as e:
            if isinstance(e, ssl.SSLCertVerificationError):
                raise PageError(f"{parts.hostname} has no valid certificate.") from None
            raise PageRetry(f"Couldn't read {parts.hostname}: {e or type(e).__name__}.") from None
        except (UnicodeError, ValueError):  # e.g. a control character in the path
            raise PageError(f"{url[:200]!r} isn't a web address.") from None
        finally:
            late.cancel()
            conn.close()
    raise PageError("The page keeps sending on to another address.")


def _hang_up(conn: http.client.HTTPConnection) -> None:
    with contextlib.suppress(OSError, AttributeError):
        # not SSLSocket.shutdown: that would drop TLS under the thread that is reading
        socket.socket.shutdown(conn.sock, socket.SHUT_RDWR)


class _Text(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.all: list[str] = []
        self.main: list[str] = []
        self._skip = 0
        self._main = 0
        self._in_title = False

    def _add(self, s: str) -> None:
        self.all.append(s)
        if self._main:
            self.main.append(s)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        if self._skip:
            return
        if tag in ("main", "article"):
            self._main += 1
        if tag in BLOCK:
            self._add("\n")
        if re.fullmatch("h[1-6]", tag):
            self._add("#" * int(tag[1]) + " ")
        elif tag == "li":
            self._add("- ")
        elif tag in ("td", "th"):
            self._add(" | ")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif not self._skip:
            if tag in BLOCK:
                self._add("\n")
            if tag in ("main", "article"):
                self._main = max(0, self._main - 1)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._skip:
            self._add(re.sub(r"\s+", " ", data))


def _tidy(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(ln for ln in lines if ln not in ("-", "|"))).strip()


def page_text(source: str) -> tuple[str, str]:
    """(title, text) of an HTML page: its main part when it marks one."""
    p = _Text()
    p.feed(source)
    p.close()
    main, everything = _tidy("".join(p.main)), _tidy("".join(p.all))
    return " ".join(p.title.split()), main if len(main) > 200 else everything


def _local(tag: Any) -> str:
    return str(tag).rsplit("}", 1)[-1].lower()


def feed_items(source: bytes) -> tuple[str, list[dict[str, str]]] | None:
    """(title, items) of an RSS or Atom feed; None when it isn't one."""
    if b"\x00" in source[:200]:  # UTF-16: read the same way as the rest, so the check below sees it
        source = source.decode("utf-16", "replace").encode()
        source = re.sub(rb"^\s*<\?xml[^>]*\?>", b"", source)
    if b"<!DOCTYPE" in source[:2000].upper() or b"<!ENTITY" in source.upper():
        return None  # feeds have neither; entities can be made to grow without end
    try:
        root = ET.fromstring(source)
    except (ET.ParseError, ValueError):
        return None
    if _local(root.tag) not in ("rss", "rdf", "feed"):
        return None
    channel = next((e for e in root if _local(e.tag) == "channel"), root)
    title = next((e.text or "" for e in channel if _local(e.tag) == "title"), "")
    items = []
    for e in root.iter():
        if _local(e.tag) not in ("item", "entry"):
            continue
        got = {"title": "", "link": "", "date": "", "text": ""}
        for c in e:
            name, text = _local(c.tag), " ".join("".join(c.itertext()).split())
            if name == "title":
                got["title"] = text
            elif name == "link":
                got["link"] = got["link"] or text or c.get("href", "")
            elif name in ("pubdate", "published", "updated", "date"):
                got["date"] = got["date"] or text
            elif name in ("description", "summary", "content", "encoded"):
                plain = page_text("".join(c.itertext()))[1]
                got["text"] = plain if len(plain) > len(got["text"]) else got["text"]
        got["text"] = got["text"][:2000]
        items.append(got)
        if len(items) == MAX_ITEMS:
            break
    return " ".join(title.split()), items


def _decode(body: bytes, content_type: str) -> str:
    m = re.search(r"charset=[\"']?([\w-]+)", content_type) or re.search(
        r"<meta[^>]+charset=[\"']?([\w-]+)", body[:2000].decode("ascii", "replace"), re.I
    )
    try:
        return body.decode(m.group(1) if m else "utf-8", "replace")
    except (LookupError, UnicodeError):  # not a text encoding, or one that can't skip bad bytes
        return body.decode("utf-8", "replace")


def read_page(url: str, *, allow_local: bool = False) -> dict[str, Any]:
    """`{url, title, text, items}`; `items` only has entries for a feed."""
    url = url.strip()
    if "://" not in url and re.match(r"[\w-]+(\.[\w-]+)+(/|$)", url):
        url = f"https://{url}"
    final, ctype, body = _get(url, allow_local, time.monotonic() + 3 * TIMEOUT)
    kind = ctype.split(";")[0].strip().lower()
    head = body[:500].lstrip().lower()
    if ("xml" in kind and "html" not in kind) or head.startswith((b"<?xml", b"<rss", b"<feed")):
        feed = feed_items(body)
        if feed:
            title, items = feed
            text = "\n\n".join(
                "\n".join(x for x in (f"## {i['title']}", i["date"], i["link"], i["text"]) if x)
                for i in items
            )
            return {"url": final, "title": title, "text": text, "items": items}
    if body.startswith(b"%PDF-"):
        try:
            pdf = pdftext.read_pdf(body)
        except pdftext.PdfProblem:
            raise PageError(f"The PDF at {final[:200]} can't be read as text.") from None
        name = unquote(urlsplit(final).path.rsplit("/", 1)[-1])
        return {"url": final, "title": name, "text": pdf.text, "items": []}
    if kind and not kind.startswith("text/") and not re.search(r"html|xml|json", kind):
        raise PageError(f"{urlsplit(final).hostname} sent a file ({kind}), not a page of text.")
    source = _decode(body, ctype)
    if "html" in kind or head.startswith((b"<!doctype html", b"<html")):
        title, text = page_text(source)
    else:
        title, text = "", source.strip()
    return {"url": final, "title": title, "text": text, "items": []}
