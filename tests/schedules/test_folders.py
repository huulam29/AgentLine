"""New files in a folder start runs (spec 025): a stepped loop on throwaway folders."""

from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path
from typing import Any

import pytest

from agentline import paths
from agentline.app import App
from agentline.builtins import default_registry
from agentline.folders import (
    FolderLoop,
    FolderProblem,
    FolderState,
    check_folder,
    circles,
    look,
    short,
    text_fields,
    watches,
)
from agentline.ledger import SqliteLedger
from agentline.pipeline import build_pipeline, parse_spec, validate_spec
from agentline.pipeline.spec import SpecError

SPEC = """\
version: 1
name: offers
start:
  fields:
    tone: {{ kind: choice, choices: [Friendly, Formal] }}
    who: {{ kind: text }}
    offer: {{ kind: long, required: true }}
trigger:
  type: folder
  folder: "{folder}"
{extra}
nodes:
  a: {{ type: action, uses: shell.run, with: {{ cmd: "{cmd}" }} }}
edges: []
"""


def spec(folder: Path, extra: str = "", cmd: str = "echo {{payload.offer}}") -> str:
    return SPEC.format(folder=folder.as_posix(), extra=extra, cmd=cmd)


class Desk:
    """An app with one watched folder; `look()` is one look of the loop."""

    def __init__(self, tmp: Path, **kw: Any) -> None:
        self.folder = tmp / "Offers"
        self.folder.mkdir(exist_ok=True)
        self.tmp, self.kw, self.now = tmp, kw, 1_000_000_000.0
        self.open()

    def open(self) -> None:
        self.app = App(SqliteLedger(self.tmp / "l.db"), backoff_base=0.01, backoff_max=0.02)
        p = build_pipeline(parse_spec(spec(self.folder, **self.kw)), default_registry())
        self.app.register_pipeline(p)
        self.loop = FolderLoop(self.app, watches([p]), clock=lambda: self.now)

    def drop(self, name: str, text: str = "hello") -> None:
        (self.folder / name).write_text(text, encoding="utf-8")

    def look(self, n: int = 1) -> int:
        return sum(self.loop.tick() for _ in range(n))

    def runs(self) -> list[Any]:
        with self.app.ledger.read() as tx:
            return list(reversed(tx.list_runs(None, 200)))

    def work(self) -> None:
        asyncio.run(self.app.worker(poll_interval=0.01).run_until_idle())

    @property
    def entry(self) -> dict[str, Any]:
        return FolderState().read()["offers"]


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path, extra="  input: { tone: Formal }")


def test_only_new_files_start_and_each_once(desk: Desk) -> None:
    desk.drop("old.txt")
    assert desk.look(3) == 0
    desk.drop("new.txt", "We offer 5 chairs")
    assert desk.look() == 0  # seen once: it may still be growing
    assert desk.look() == 1 and desk.look(3) == 0
    [run] = desk.runs()
    assert run.payload == {
        "tone": "Formal",
        "offer": "We offer 5 chairs",
        "file_name": "new.txt",
        "pipeline": "offers",
        "who": "",
    }
    assert sorted(x.name for x in desk.folder.iterdir()) == ["new.txt", "old.txt"]


def test_a_file_is_read_when_it_stops_changing(desk: Desk) -> None:
    desk.look()
    desk.drop("a.txt", "one")
    desk.look()
    desk.drop("a.txt", "one two")
    assert desk.look() == 0
    desk.drop("b.txt", "")  # empty: nothing written yet
    assert desk.look() == 1 and desk.look(2) == 0
    assert desk.runs()[0].payload["offer"] == "one two"


def test_edits_and_copies_back(desk: Desk) -> None:
    desk.look()
    desk.drop("a.txt", "one")
    assert desk.look(2) == 1
    desk.drop("a.txt", "one, edited in place")
    assert desk.look(3) == 0
    (desk.folder / "a.txt").rename(desk.tmp / "a.txt")
    desk.look()
    (desk.tmp / "a.txt").rename(desk.folder / "a.txt")
    assert desk.look(3) == 0  # the same file came back
    (desk.folder / "a.txt").unlink()
    desk.look()
    desk.drop("a.txt", "another offer under the same name")
    assert desk.look(3) == 1


def test_files_that_came_while_closed_start_and_none_twice(desk: Desk) -> None:
    desk.look()
    desk.drop("a.txt", "a")
    desk.look(2)
    desk.drop("b.txt", "b")
    desk.open()
    assert desk.look(3) == 1
    # stopped between the submit and the note: the same key makes no second run
    with FolderState().edit("offers") as e:
        del e["files"]["b.txt"]
    desk.open()
    assert desk.look(3) == 0 and len(desk.runs()) == 2


def test_an_unplugged_drive_brings_nothing_new(desk: Desk) -> None:
    desk.drop("old.txt")
    desk.look()
    away = desk.tmp / "away"
    desk.folder.rename(away)
    assert desk.look(2) == 0 and "no folder" in desk.entry["error"]
    desk.folder.mkdir()  # an empty mount point
    assert desk.look(2) == 0 and desk.entry["error"] is None
    desk.folder.rmdir()
    away.rename(desk.folder)
    assert desk.look(3) == 0 and desk.runs() == []


def test_a_few_at_a_time_and_none_lost(desk: Desk) -> None:
    desk.look()
    for i in range(8):
        desk.drop(f"{i}.txt", f"offer {i}")
    assert desk.look(4) == 3
    desk.work()
    assert desk.look(2) == 3
    desk.work()
    assert desk.look(2) == 2
    assert {r.payload["offer"] for r in desk.runs()} == {f"offer {i}" for i in range(8)}


def test_failures_in_a_row_stop_it_until_resumed(tmp_path: Path) -> None:
    desk = Desk(tmp_path, cmd="exit 3")
    desk.look()
    for i in range(9):
        desk.drop(f"{i}.txt", str(i))
    for _ in range(5):
        desk.look(2)
        desk.work()
    n = len(desk.runs())
    assert 5 <= n <= 7 and desk.look(3) == 0
    desk.now = desk.runs()[-1].created_at + 1
    FolderState().note("offers", desk.folder.as_posix(), desk.now)  # Resume
    assert desk.look(2) == min(3, 9 - n)


def test_unreadable_files_are_named_and_start_nothing(desk: Desk) -> None:
    desk.look()
    (desk.folder / "photo.png").write_bytes(b"\x89PNG....")
    desk.drop("ok.txt", "fine")
    assert desk.look(3) == 1
    [p] = desk.entry["problems"]
    assert p["name"] == "photo.png" and "Pictures" in p["why"]


def test_what_is_left_alone(desk: Desk) -> None:
    desk.look()
    for name in (".hidden", "~$offer.docx", "big.pdf.crdownload", "x.part"):
        desk.drop(name)
    (desk.folder / "sub").mkdir()
    (desk.folder / "sub" / "deep.txt").write_text("x")
    secret = desk.tmp / "secret.txt"
    secret.write_text("secret")
    with contextlib.suppress(OSError):  # Windows without the right to make links
        os.symlink(secret, desk.folder / "link.txt")
    assert desk.look(3) == 0 and desk.runs() == []


def test_paused_time_is_not_caught_up(desk: Desk) -> None:
    desk.look()
    desk.loop.watches[0].enabled = False
    desk.look()
    desk.drop("while-paused.txt")
    desk.look(2)
    desk.loop.watches[0].enabled = True
    assert desk.look(3) == 0
    desk.drop("after.txt")
    assert desk.look(2) == 1


def test_which_folders_can_be_watched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "me"
    for d in ("Offers", ".ssh/x"):
        (home / d).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    assert check_folder("~/Offers") == (home / "Offers").resolve()
    assert short(str(home / "Offers")) == "~/Offers" == short("~/Offers")
    assert short("/srv/in") == "/srv/in"
    data = paths.home()
    data.mkdir(parents=True, exist_ok=True)
    for bad in ("", "Offers", "~", "/", "~/Nope", "~/.ssh/x", str(data), str(data / "files")):
        with pytest.raises(FolderProblem):
            check_folder(bad)


def test_too_many_files_say_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("agentline.folders.MAX_FILES", 3)
    for i in range(5):
        (tmp_path / f"{i}.txt").write_text("x")
    with pytest.raises(FolderProblem, match="more than 3 files"):
        look(tmp_path)


def test_the_format(tmp_path: Path) -> None:
    ok = parse_spec(spec(tmp_path))
    assert text_fields(ok) == ["offer", "who"] and watches(
        [type("P", (), {"name": "x", "spec": ok})]
    )
    for extra, why in (
        ("  into: tone", "isn't a text field"),
        ("  into: nope", "isn't a text field"),
        ("  schedule: '0 8 * * *'", "only applies to schedule"),
        ("  input: { file_name: x }", "fill in 'file_name'"),
        ("  input: { who: { password: hunter2hunter2 } }", "password"),
    ):
        text = spec(tmp_path, extra)
        try:
            found = [i.message for i in validate_spec(parse_spec(text), default_registry())]
        except SpecError as e:
            found = [i.message for i in e.issues]
        assert any(why in m for m in found), (extra, found)
    with pytest.raises(SpecError, match="full path"):
        parse_spec(spec(Path("Offers")))


def test_pipelines_that_start_each_other_wait(tmp_path: Path) -> None:
    def make(name: str, watches_: Path, saves: Path, enabled: str = "true") -> Any:
        text = f"""\
version: 1
name: {name}
start: {{ fields: {{ offer: {{ kind: long }} }} }}
trigger: {{ type: folder, folder: "{watches_.as_posix()}", enabled: {enabled} }}
nodes:
  s:
    type: action
    uses: file.save
    with: {{ name: "x.md", content: "{{{{payload.offer}}}}", folder: "{saves.as_posix()}" }}
edges: []
"""
        return build_pipeline(parse_spec(text), default_registry())

    a, b, c, out = (tmp_path / n for n in ("A", "B", "C", "Out"))
    for f in (a, b, c, out):
        f.mkdir()
    ring = [make("one", a, b), make("two", b, c), make("three", c, a)]
    row = [make("one", a, b), make("two", b, out), make("three", c, a)]
    broken = [ring[0], make("two", b, c, "false"), ring[2]]
    assert circles(ring)["one"] == ["one", "two", "three"] and len(circles(ring)) == 3
    assert circles(row) == {} and circles(broken) == {}

    app = App(SqliteLedger(tmp_path / "l.db"))
    for p in ring:
        app.register_pipeline(p)
    loop = FolderLoop(app, watches(ring))
    loop.tick()
    (a / "new.txt").write_text("hi")
    assert sum(loop.tick() for _ in range(3)) == 0
    why = FolderState().read()["one"]["error"]
    assert "It and Two and Three start each other" in why
    loop.watches = watches(row)  # a folder was changed: what waited goes on
    assert sum(loop.tick() for _ in range(2)) == 1
