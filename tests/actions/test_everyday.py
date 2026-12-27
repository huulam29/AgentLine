"""web.read, file.save and email.send (spec 019), against servers in this process."""

from __future__ import annotations

import contextlib
import socket
import socketserver
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

import pytest

from agentline import connections, paths, plainvalue
from agentline.actions import EmailSend, FileSave
from agentline.actions.everyday import file_name, folder_for
from agentline.config import Config
from agentline.errors import PermanentError
from agentline.integrations import webpage
from agentline.integrations.email import MailAccount, MailError
from agentline.pipeline import parse_spec, validate_spec
from agentline.preflight import _integration_issues
from tests.test_pdftext import pdf

from .conftest import Harness

PAGE = (
    """<!DOCTYPE html><html><head><title>Bakery  news</title><style>p{}</style></head>
<body><nav>Home | About</nav><main><h1>New oven</h1><p>We bought an <b>oven</b> &amp; a mixer.</p>
<ul><li>Bigger</li><li>Faster</li></ul><script>alert(1)</script>"""
    + "<p>More text.</p>" * 30
    + """
</main><footer>Copyright</footer></body></html>"""
)
FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>News</title>
<item><title>One</title><link>https://x.test/1</link><pubDate>Mon</pubDate>
<description>&lt;p&gt;First &lt;b&gt;story&lt;/b&gt;&lt;/p&gt;</description></item>
<item><title>Two</title><link>https://x.test/2</link></item></channel></rss>"""


class Site(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        kind, code, body = "text/html; charset=utf-8", 200, PAGE.encode()
        if self.path == "/feed":
            kind, body = "application/rss+xml", FEED.encode()
        elif self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "http://10.0.0.1/secret")
            self.end_headers()
            return
        elif self.path == "/moved":
            self.send_response(301)
            self.send_header("Location", "/")
            self.end_headers()
            return
        elif self.path == "/gone":
            code = 404
        elif self.path == "/busy":
            code = 503
        elif self.path == "/photo":
            kind, body = "image/png", b"\x89PNG"
        elif self.path == "/the%20offer.pdf":
            kind, body = "application/pdf", pdf(["We can deliver on Friday."])
        elif self.path == "/scan.pdf":
            kind, body = "application/pdf", pdf([""])
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a: Any) -> None: ...


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _serve(server: socketserver.BaseServer) -> threading.Thread:
    t = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    t.start()
    return t


@pytest.fixture
def site() -> Iterator[str]:
    with _Server(("127.0.0.1", 0), Site) as s:
        _serve(s)
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


# -- web.read -------------------------------------------------------------------------------
def test_reads_the_main_part_of_a_page(site: str) -> None:
    got = webpage.read_page(f"{site}/moved", allow_local=True)
    assert got["title"] == "Bakery news" and got["url"] == f"{site}/"
    assert got["text"].startswith("# New oven\n\nWe bought an oven & a mixer.\n\n- Bigger")
    assert not any(x in got["text"] for x in ("alert", "About", "Copyright"))


def test_reads_a_feed(site: str) -> None:
    got = webpage.read_page(f"{site}/feed", allow_local=True)
    assert got["title"] == "News" and [i["title"] for i in got["items"]] == ["One", "Two"]
    assert got["items"][0] == {
        "title": "One", "link": "https://x.test/1", "date": "Mon", "text": "First story",
    }  # fmt: skip
    assert "## Two" in got["text"]


def test_a_server_that_trickles_its_headers_is_hung_up_on() -> None:
    lines = socket.create_server(("127.0.0.1", 0))

    def trickle() -> None:
        conn, _ = lines.accept()
        with conn, contextlib.suppress(OSError):
            conn.sendall(b"HTTP/1.1 200 OK\r\nX: ")
            for _ in range(200):
                conn.sendall(b"a")
                time.sleep(0.05)

    threading.Thread(target=trickle, daemon=True).start()
    start = time.monotonic()
    with lines, pytest.raises(webpage.PageRetry, match=r"Couldn't read|too long"):
        webpage._get(f"http://127.0.0.1:{lines.getsockname()[1]}/", True, start + 0.3)
    assert time.monotonic() - start < 3


def test_reads_a_pdf(site: str) -> None:
    got = webpage.read_page(f"{site}/the%20offer.pdf", allow_local=True)
    assert got["title"] == "the offer.pdf" and got["text"] == "We can deliver on Friday."
    with pytest.raises(webpage.PageError, match="can't be read as text"):
        webpage.read_page(f"{site}/scan.pdf", allow_local=True)


def test_a_feed_with_entities_is_not_expanded() -> None:
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel/></rss>'
    assert webpage.feed_items(bomb) is None
    assert webpage.feed_items(bomb.decode().encode("utf-16")) is None
    plain = "<rss><channel><title>Né</title><item><title>a</title></item></channel></rss>"
    got = webpage.feed_items(plain.encode("utf-16"))
    assert got is not None and got[0] == "Né" and got[1][0]["title"] == "a"


@pytest.mark.parametrize("charset", ["idna", "zip", "utf-8"])
def test_an_odd_charset_never_fails_the_page(charset: str) -> None:
    assert webpage._decode(b"hello", f"text/html; charset={charset}") == "hello"


@pytest.mark.parametrize("path", ["/", "/moved"])
def test_this_computer_and_its_network_are_not_opened(site: str, path: str) -> None:
    with pytest.raises(webpage.PageError, match="on this computer or its network"):
        webpage.read_page(site + path)


@pytest.mark.parametrize(
    "ip,public",
    [("127.0.0.1", False), ("10.1.2.3", False), ("169.254.169.254", False), ("::1", False),
     ("::ffff:127.0.0.1", False), ("2002:7f00:1::", False), ("fd00::1", False),
     ("0.0.0.0", False), ("100.64.0.1", False), ("224.0.0.1", False), ("93.184.216.34", True),
     ("2606:2800:220:1::1", True), ("::127.0.0.1", False), ("fec0::1", False),
     ("64:ff9b::10.1.2.3", False), ("64:ff9b::93.184.216.34", True)],
)  # fmt: skip
def test_public_addresses(ip: str, public: bool) -> None:
    assert webpage._public(ip) is public


def test_a_redirect_is_checked_too(site: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webpage, "_public", lambda ip: ip == "127.0.0.1")
    with pytest.raises(webpage.PageError, match=r"10\.0\.0\.1 is on this computer"):
        webpage.read_page(f"{site}/away")


@pytest.mark.parametrize(
    "url,error",
    [("file:///etc/passwd", "isn't a web address"), ("ftp://x.test/a", "isn't a web address"),
     ("https://me:pw@x.test/", "password"), ("http://x.test:99999/", "isn't a web address"),
     ("just words", "isn't a web address")],
)  # fmt: skip
def test_only_plain_web_addresses(url: str, error: str) -> None:
    with pytest.raises(webpage.PageError, match=error):
        webpage.read_page(url)


def test_page_errors_say_whether_to_try_again(site: str) -> None:
    with pytest.raises(webpage.PageError, match="no such page"):
        webpage.read_page(f"{site}/gone", allow_local=True)
    with pytest.raises(webpage.PageError, match="not a page of text"):
        webpage.read_page(f"{site}/photo", allow_local=True)
    with pytest.raises(webpage.PageRetry, match="503"):
        webpage.read_page(f"{site}/busy", allow_local=True)


def test_web_read_in_a_pipeline(h: Harness, site: str) -> None:
    h.pipeline(f"""
version: 1
name: w
nodes:
  read:
    type: action
    uses: web.read
    with:
      url: "{{{{payload.url}}}}\\n{site}/feed\\n{site}/gone"
      max_chars: 40
      allow_local: true
""")
    run = h.submit("w", {"url": f"{site}/"})
    h.drain()
    got = h.app.result(run, "read")
    assert got["title"] == "Bakery news" and len(got["items"]) == 2
    assert [p["truncated"] for p in got["pages"]] == [True, True]
    assert len(got["failed"]) == 1 and "no such page" in got["failed"][0]
    assert f"# Bakery news\n{site}/\n" in got["text"]


# -- file.save ------------------------------------------------------------------------------
SAVE = """
version: 1
name: s
nodes:
  save: {{ type: action, uses: file.save, with: {{ content: "{{{{payload.report}}}}", {rest} }} }}
"""


def save(h: Harness, rest: str, report: Any) -> dict[str, Any]:
    h.pipeline(SAVE.format(rest=rest))
    run = h.submit("s", {"report": report})
    h.drain()
    assert h.status(run) == "done", h.app.get_run(run)
    return h.app.result(run, "save")


def test_saves_a_whole_output_as_a_document(h: Harness) -> None:
    got = save(h, 'name: "Weekly update"', {"title": "Hi", "key_points": ["a", "b"], "ok": True})
    path = Path(got["path"])
    assert path.parent == paths.files_dir().resolve() and got["name"] == "Weekly update.md"
    assert path.read_text() == "## Title\n\nHi\n\n## Key points\n\n- a\n- b\n\n## Ok\n\nYes\n"


def test_a_table_and_modes(h: Harness, tmp_path: Path) -> None:
    where = f'folder: "{(tmp_path / "out").as_posix()}"'
    rows = {"rows": [{"name": "Ana", "total_eur": 3}, {"name": "=HYPERLINK(1)", "note": "x"}]}
    got = save(h, f'name: "t.csv", {where}', rows)
    text = Path(got["path"]).read_text(encoding="utf-8-sig")
    assert text.splitlines() == ["Name,Total eur,Note", "Ana,3,", "'=HYPERLINK(1),,x"]
    assert save(h, f'name: "t.csv", {where}', "again")["name"] == "t-2.csv"
    assert save(h, f'name: "t.csv", if_exists: replace, {where}', "x")["name"] == "t.csv"
    log = f'name: "log.txt", if_exists: append, {where}'
    save(h, log, "one")
    assert Path(save(h, log, "two")["path"]).read_text() == "one\ntwo\n"
    assert not list((tmp_path / "out").glob(".agentline-*"))


def test_an_excel_file_with_a_sheet_for_each_table(h: Harness, tmp_path: Path) -> None:
    from agentline.tables import read_rows

    where = f'folder: "{(tmp_path / "out").as_posix()}"'
    rows = [{"name": "Ana", "tags": ["a", "b"]}, {"name": "=A1()", "total_eur": 3}]
    got = save(h, f'name: "t.xlsx", {where}', {"title": "x", "people": rows})
    data = Path(got["path"]).read_bytes()
    assert read_rows("t.xlsx", data).rows == [
        ["Name", "Tags", "Total eur"], ["Ana", "a, b", ""], ["=A1()", "", "3"],
    ]  # fmt: skip
    one = save(h, f'name: "u.xlsx", {where}', {"title": "Hi", "ok": True})
    assert read_rows("u.xlsx", Path(one["path"]).read_bytes()).rows == [
        ["Ok", "Title"],
        ["Yes", "Hi"],
    ]
    text = save(h, f'name: "v.xlsx", {where}', "one\ntwo")
    assert read_rows("v.xlsx", Path(text["path"]).read_bytes()).rows == [["Text"], ["one"], ["two"]]
    said = FileSave().check_params({"name": "t.XLSX", "if_exists": "append"})
    assert [p for p, _ in said] == ["if_exists"]


async def _receipts(_request: Any) -> Any:
    return {"receipts": [{"seller": "Rail", "amount": "18.40", "date": "2026-03-12"}]}


@pytest.mark.parametrize("name", ["t.csv", "t.xlsx"])
@pytest.mark.parametrize("what", ["doc", "doc.receipts"])
def test_columns_come_in_the_order_of_the_steps_schema(h: Harness, name: str, what: str) -> None:
    from agentline.tables import read_rows

    h.pipeline(
        """
version: 1
name: s
nodes:
  doc:
    type: agent
    runner: fn
    prompt: x
    output_schema:
      type: object
      properties:
        receipts:
          type: array
          items: { type: object, properties: { date: {}, seller: {}, amount: {} } }
  save: { type: action, uses: file.save, in: [doc], with: { content: "{{WHAT}}", name: NAME } }
edges: [{ from: doc, to: save }]
""".replace("WHAT", what).replace("NAME", name),
        agent=_receipts,
    )
    run = h.submit("s", {})
    h.drain()
    assert h.status(run) == "done", h.app.get_run(run)
    data = Path(h.app.result(run, "save")["path"]).read_bytes()
    assert read_rows(name, data).rows[0] == ["Date", "Seller", "Amount"]


async def _big(_request: Any) -> str:
    return "word " * 80_000


def test_a_large_output_is_saved_whole(h: Harness) -> None:
    h.pipeline(
        """
version: 1
name: big
nodes:
  write: { type: agent, runner: fn, prompt: x, out: doc }
  save:
    { type: action, uses: file.save, in: [doc], with: { content: "{{doc}}", name: big.txt } }
edges: [write -> save]
""",
        agent=_big,
    )
    run = h.submit("big")
    h.drain()
    assert Path(h.app.result(run, "save")["path"]).read_text() == "word " * 80_000 + "\n"


def test_a_crash_around_the_save_leaves_one_file(h: Harness) -> None:
    h.pipeline(SAVE.format(rest="name: a.txt"))
    run = h.submit("s", {"report": "text"})
    h.leave_intent(run, "save", "save")
    paths.files_dir().mkdir(parents=True, exist_ok=True)
    (paths.files_dir() / "a.txt").write_bytes(b"text\n")
    h.drain()
    assert h.status(run) == "done"
    assert [p.name for p in paths.files_dir().iterdir()] == ["a.txt"]


@pytest.mark.parametrize(
    "name,safe",
    [("../../etc/x.md", "etc-x.md"), ("a/b\\c.txt", "a-b-c.txt"), ("Plan: Q3?", "Plan- Q3.md"),
     (".bashrc.txt", "bashrc.txt"), ("CON.txt", "CON-file.txt"), ("...", "result.md"),
     ("v1.2 notes", "v1.2 notes.md"), ("a\nb.md", "a-b.md")],
)  # fmt: skip
def test_file_names_from_templates_stay_in_the_folder(name: str, safe: str) -> None:
    assert file_name(name) == safe


def test_what_file_save_refuses(tmp_path: Path) -> None:
    with pytest.raises(PermanentError, match=r"not in \.sh"):
        file_name("run.sh")
    with pytest.raises(PermanentError, match="own data folder"):
        folder_for(str(paths.home() / "pipelines"))
    with pytest.raises(PermanentError, match="full path"):
        folder_for("../pipelines")
    assert folder_for("reports") == (paths.files_dir() / "reports").resolve()
    said = FileSave().check_params({"folder": "/x/{{payload.a}}", "if_exists": "maybe"})
    assert [p for p, _ in said] == ["folder", "if_exists"]


def test_the_checks_show_in_the_editor() -> None:
    from agentline.builtins import default_registry

    spec = parse_spec(SAVE.format(rest='name: a.md, folder: "{{payload.dir}}"'))
    issues = validate_spec(spec, default_registry(Config()), Config())
    assert [i.path for i in issues] == ["nodes.save.with.folder"]


# -- email.send -----------------------------------------------------------------------------
class Mail(socketserver.StreamRequestHandler):
    """Enough of a mail server for one message on a connection."""

    def handle(self) -> None:
        srv: Any = self.server
        self.wfile.write(b"220 hi\r\n")
        while line := self.rfile.readline():
            verb = line.split()[0].upper() if line.split() else b""
            if verb == b"EHLO":
                self.wfile.write(b"250-hi\r\n250 AUTH PLAIN\r\n")
            elif verb == b"AUTH":
                ok = srv.password_ok
                self.wfile.write(b"235 ok\r\n" if ok else b"535 no\r\n")
            elif verb == b"RCPT" and b"nobody" in line:
                self.wfile.write(b"550 no such user\r\n")
            elif verb == b"DATA":
                self.wfile.write(b"354 go\r\n")
                body = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    body += part
                srv.messages.append(body.decode())
                self.wfile.write(b"250 ok\r\n")
            elif verb == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 ok\r\n")


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with _Server(("127.0.0.1", 0), Mail) as s:
        s.messages, s.password_ok = [], True  # type: ignore[attr-defined]
        _serve(s)
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(s.server_address[1]))
        monkeypatch.setenv("SMTP_USER", "me@bakery.test")
        monkeypatch.setenv("SMTP_PASSWORD", "app-password-1")
        yield s
        s.shutdown()


SEND = """
version: 1
name: m
nodes:
  send:
    type: action
    uses: email.send
    max_attempts: 2
    with: { to: "{{payload.to}}", subject: "News: {{payload.title}}", text: "{{payload.body}}" }
"""


def test_sends_one_email(h: Harness, mail: Any) -> None:
    h.pipeline(SEND)
    run = h.submit(
        "m",
        {"to": "Ana <ana@x.test>, bo@x.test", "title": "a\nBcc: evil@x.test", "body": {"a": "é"}},
    )
    h.drain()
    assert h.app.result(run, "send") == {
        "sent": True, "to": ["ana@x.test", "bo@x.test"], "refused": [],
    }  # fmt: skip
    (sent,) = mail.messages
    head = sent.split("\r\n\r\n")[0]
    assert "Subject: News: a Bcc: evil@x.test" in head and "\nBcc:" not in head
    assert "From: me@bakery.test" in head and "app-password" not in sent


ATTACH = """
version: 1
name: m
nodes:
  send:
    type: action
    uses: email.send
    with: { to: ana@x.test, subject: News, text: Hi, attach: "{{payload.v}}", file_name: "NAME" }
"""


@pytest.mark.parametrize(
    "name,value,sent_as",
    [("Zoë.xlsx", {"rows": [{"a": "1"}]}, "Zoë.xlsx"), ("", {"rows": [{"a": "1"}]}, "Result.xlsx"),
     ("", "Only text", "Result.txt"), ("../../n.csv", [{"a": "1"}], "n.csv"), ("x.md", "", None)],
)  # fmt: skip
def test_a_result_goes_along_as_a_file(
    h: Harness, mail: Any, name: str, value: Any, sent_as: str | None
) -> None:
    from email import message_from_string
    from email.policy import default

    from agentline.tables import read_rows

    h.pipeline(ATTACH.replace("NAME", name))
    run = h.submit("m", {"v": value})
    h.drain()
    assert h.status(run) == "done", h.app.get_run(run)
    (sent,) = mail.messages
    m = message_from_string(sent, policy=default)
    assert m.get_body().get_content().strip() == "Hi"  # type: ignore[union-attr]
    files = list(m.iter_attachments())  # type: ignore[attr-defined]
    assert [f.get_filename() for f in files] == ([sent_as] if sent_as else [])
    if sent_as and sent_as.endswith(("xlsx", "csv")):
        assert read_rows(sent_as, files[0].get_payload(decode=True)).rows == [["A"], ["1"]]


def test_a_file_too_big_or_of_no_known_kind_sends_nothing(
    h: Harness, mail: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agentline.actions.everyday.MAX_ATTACHMENT", 10)
    for name, said in (("a.txt", "too big for an email"), ("a.exe", "not in .exe")):
        h.pipeline(ATTACH.replace("NAME", name))
        run = h.submit("m", {"v": "word " * 20})
        h.drain()
        assert said in str(h.execution(run, "send#1").error)
    assert mail.messages == []


def test_a_crash_while_sending_asks_a_person(h: Harness, mail: Any) -> None:
    h.pipeline(SEND)
    run = h.submit("m", {"to": "ana@x.test", "title": "t", "body": "b"})
    h.leave_intent(run, "send", "send")
    h.drain()
    assert h.execution(run, "send#1").status == "needs-review" and mail.messages == []


def test_a_wrong_password_and_a_refused_address(h: Harness, mail: Any) -> None:
    h.pipeline(SEND)
    refused = h.submit("m", {"to": "nobody@x.test", "title": "t", "body": "b"})
    h.drain()
    assert "refused the address" in str(h.execution(refused, "send#1").error)
    mail.password_ok = False
    run = h.submit("m", {"to": "ana@x.test", "title": "t", "body": "b"})
    h.drain()
    ex = h.execution(run, "send#1")
    assert ex.status == "dead" and "app password" in str(ex.error)
    assert h.effects(run) == {}  # nothing was even tried: a retry is safe
    assert connections.test("email")["ok"] is False
    mail.password_ok = True
    assert connections.test("email") == {
        "ok": True, "message": "Signed in to 127.0.0.1. No email was sent.",
    }  # fmt: skip


@pytest.mark.parametrize("to", ["ana", "a@b, not one", "a b@x.test"])
def test_addresses_are_checked(h: Harness, mail: Any, to: str) -> None:
    h.pipeline(SEND)
    run = h.submit("m", {"to": to, "title": "t", "body": "b"})
    h.drain()
    assert "isn't an email address" in str(h.execution(run, "send#1").error)
    assert mail.messages == []


def test_the_mail_server_is_known_from_the_address() -> None:
    env = {"SMTP_USER": "me@gmail.com", "SMTP_PASSWORD": "x"}
    account = MailAccount.from_env(env)
    assert (account.host, account.port, account.sender) == ("smtp.gmail.com", 587, "me@gmail.com")
    assert "password='x'" not in repr(account)
    with pytest.raises(MailError, match="isn't connected"):
        MailAccount.from_env({"SMTP_USER": "me@bakery.test", "SMTP_PASSWORD": "x"})


def test_setup_asks_for_what_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from agentline.builtins import default_registry

    for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    node, reg = parse_spec(SEND).nodes["send"], default_registry(Config())

    def asked() -> list[str]:
        return [f["name"] for i in _integration_issues(node, reg) for f in i.action["fields"]]

    assert asked() == ["SMTP_USER", "SMTP_PASSWORD"]
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    monkeypatch.setenv("SMTP_USER", "me@bakery.test")
    assert asked() == ["SMTP_HOST"]
    monkeypatch.setenv("SMTP_USER", "me@icloud.com")
    assert asked() == [] and isinstance(reg.actions["email.send"], EmailSend)


def test_plain_text_of_a_value() -> None:
    assert plainvalue.as_value('{"a": 1}') == {"a": 1} and plainvalue.as_value("{x}") == "{x}"
    assert plainvalue.to_text([{"name": "A", "url": "u"}]) == "- Name: A; URL: u"
    assert plainvalue.rows({"a": [{"x": 1}], "b": [{"x": 2}]}) is None
