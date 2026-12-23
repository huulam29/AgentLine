"""How much room Agentline's data takes, in the words of the app (Settings > General).

It only looks: names and sizes, no contents, links not followed. A data folder can hold whole
checkouts, so a look ends after `LIMIT` seconds and then says that it is incomplete.
"""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agentline import paths

LIMIT = 5.0
_CODE = (paths.MIRRORS, paths.WORKTREES, paths.PROBES)

# (key, name, what to know about it), in the order shown when sizes are equal
GROUPS = {
    "runs": ("Runs and their results", "Delete runs you don't need under Runs > Select."),
    "files": ("Files your pipelines saved", "In the files folder of the data folder."),
    "chat": ("Chat conversations and pictures", None),
    "pipelines": ("Pipelines and their history", None),
    "deleted": ("Recently deleted pipelines", "Delete them for good under Pipelines."),
    "code": ("Copies of code projects", "Made again when a pipeline needs them."),
    "safety": (
        "Copies made before an update or a restore",
        "Agentline never removes these. Keep the newest until you are sure all is well.",
    ),
    "other": ("Settings and records", None),
}


class _Look:
    def __init__(self, clock: Callable[[], float]) -> None:
        self.clock, self.until, self.complete = clock, clock() + LIMIT, True

    def size(self, path: Path) -> int:
        """Bytes in a file or folder; what can't be read counts as nothing."""
        try:
            if path.is_symlink() or not path.is_dir():
                return path.lstat().st_size
        except OSError:
            return 0
        total, todo = 0, [str(path)]
        while todo:
            if self.clock() > self.until:
                self.complete = False
                break
            try:
                with os.scandir(todo.pop()) as entries:
                    for e in entries:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                todo.append(e.path)
                            else:
                                total += e.stat(follow_symlinks=False).st_size
                        except OSError:
                            continue
            except OSError:
                continue
        return total


def _group(name: str, ledger: str) -> str:
    if name.startswith(ledger):
        rest = name[len(ledger) :]
        if rest in ("", "-wal", "-shm", "-journal"):
            return "runs"
        if rest.startswith(".v") and "-backup-" in rest:
            return "safety"
    if name in _CODE:
        return "code"
    return {
        paths.ARTIFACTS: "runs",
        paths.FILES: "files",
        paths.ASSISTANT: "chat",
        paths.PIPELINES: "pipelines",
        paths.DELETED: "deleted",
    }.get(name, "other")


def _inside(path: Path) -> list[Path]:
    try:
        return list(path.iterdir())
    except OSError:
        return []


def overview(
    ledger: Path | None, pipelines: Path, clock: Callable[[], float] = time.monotonic
) -> dict[str, Any]:
    """`{total, free, complete, groups: [{key, name, bytes, about}]}`, biggest first. The ledger
    and the pipelines folder count wherever they are kept."""
    home, look = paths.home(), _Look(clock)
    db = ledger if ledger is not None else home / paths.LEDGER
    todo = [(p, _group(p.name, db.name)) for p in _inside(home)]
    if db.parent.resolve() != home.resolve():
        near = [(p, _group(p.name, db.name)) for p in _inside(db.parent)]
        todo += [(p, g) for p, g in near if p.name.startswith(db.name) and g in ("runs", "safety")]
    if not pipelines.resolve().is_relative_to(home.resolve()):
        todo.append((pipelines, "pipelines"))
    before = f"{home.name}.before-restore-"
    todo += [(p, "safety") for p in _inside(home.parent) if p.name.startswith(before)]
    sizes = dict.fromkeys(GROUPS, 0)
    for path, group in todo:
        sizes[group] += look.size(path)
    order = sorted((k for k in GROUPS if sizes[k]), key=lambda k: -sizes[k])
    try:
        free: int | None = shutil.disk_usage(home).free
    except OSError:
        free = None
    return {
        "total": sum(sizes.values()),
        "free": free,
        "complete": look.complete,
        "groups": [
            {"key": k, "name": GROUPS[k][0], "about": GROUPS[k][1], "bytes": sizes[k]}
            for k in order
        ],
    }
