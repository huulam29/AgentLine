"""Try Agentline Studio with example data: `uv run python -m demo.studio --open`.

Makes a throwaway data folder, runs a few example pipelines through the real engine against a
stand-in model (`fake_ai.py`: no network, no cost), spreads those runs over the last two weeks,
then starts the real `serve` on it. Your own data folder is never touched. Build the web UI
first (`cd web && npm run build`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from demo.studio.examples import EXAMPLES

ROOT = Path(__file__).resolve().parents[2]
DAY = 86400.0

TEXTS = [
    "Team, travel is running 18% over plan this quarter. Let's move the two on-site visits to"
    " video calls. Dana, please send the new travel rules by Friday.",
    "Facilities update: we get the keys on March 2. Internet is booked for the week before and"
    " access cards are still open. Please confirm the internet date.",
    "Interview notes, Maple Bakery: they want orders and invoices in one place. Price matters"
    " less than being set up within a day.",
    "Newsletter draft: our winter hours start Monday. The shop closes at 5 pm on weekdays.",
]

IMPORT_YAML = """\
version: 1
name: import-orders
description: Reads the day's orders file and checks it before anything else runs
trigger: { type: manual }
start: { input: json, template: { file: orders.csv } }
nodes:
  read-file:
    type: action
    uses: shell.run
    description: Opens the orders file
    with: { cmd: "test -f no-such-orders.csv || { echo 'orders.csv: no such file' >&2; exit 1; }" }
"""


def _env(home: Path) -> None:
    os.environ.update(
        AGENTLINE_HOME=str(home),
        DEMO_AI_KEY="demo-key-not-real",
        AGENTLINE_TRIAGE="off",
        AGENTLINE_REVIEW="off",
        AGENTLINE_ADVISOR="off",
        AGENTLINE_TELEMETRY="off",
    )
    for name in ("AGENTLINE_CONFIG", "AGENTLINE_API_TOKEN"):
        os.environ.pop(name, None)


def _config(home: Path, port: int) -> Path:
    from agentline import paths

    toml = home / "agentline.toml"
    toml.write_text(
        "\n".join(
            [
                "[providers.demo]",
                'type = "openai-compatible"',
                f'base_url = "http://127.0.0.1:{port}"',
                'api_key_env = "DEMO_AI_KEY"',
                "",
                "[models.demo-swift]",
                'provider = "demo"',
                'model = "demo/swift"',
                "input_usd_per_mtok = 40.0",
                "output_usd_per_mtok = 200.0",
                "",
            ]
        ),
        encoding="utf-8",
    )
    marker = paths.harness_migration_marker()  # a new install: nothing to migrate
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("demo\n", encoding="utf-8")
    choice = {"assistant": {"harness": "builtin", "model": "demo-swift"}, "dismissed": True}
    choice["vision"] = "demo-swift"
    (home / "setup.json").write_text(json.dumps(choice), encoding="utf-8")
    return toml


def _pipelines(folder: Path) -> None:
    from agentline.templates import copy_template

    for name in dict.fromkeys(["summarize-and-approve", *(e.pipeline for e in EXAMPLES)]):
        copy_template(name, folder)
    d = folder / "import-orders"
    d.mkdir(parents=True)
    (d / "pipeline.yaml").write_text(IMPORT_YAML, encoding="utf-8")


async def _seed(home: Path, runs: int) -> None:
    from agentline import App
    from agentline.ledger import ledger_from_url
    from agentline.live import LivePipelines

    app = App(ledger_from_url(str(home / "agentline.db")), backoff_base=0.01, backoff_max=0.02)
    live = LivePipelines(app, home / "pipelines", home / "agentline.toml")
    for name, problem in live.last.get("problems", {}).items():
        print(f"demo pipeline not loaded: {name}: {problem}", file=sys.stderr)
    rng = random.Random(7)
    examples = [e for e in EXAMPLES if e.seed]
    ids: list[str] = []
    everyday = 0
    for i in range(runs):
        if i % 6 == 4:
            sub = await app.submit("import-orders", {"file": "orders.csv"})
        elif i % 3:  # two of three from the everyday templates, the rest summaries
            e = examples[everyday % len(examples)]
            everyday += 1
            fields = app.graph(e.pipeline).meta["spec"].start.fields
            payload = e.payload or {f.name: f.example for f in fields.values()}
            sub = await app.submit(e.pipeline, payload)
        else:
            sub = await app.submit("summarize-and-approve", {"text": f"{TEXTS[i % 4]} ({i + 1})"})
        ids.append(sub.run_id)
    stop = asyncio.Event()
    worker = asyncio.create_task(app.worker(concurrency=4).run(stop))
    await _settled(app, ids)
    waiting = [i for i in ids if app.get_run(i).status == "waiting"]
    for n, run_id in enumerate(waiting[:-2]):  # the last two stay for you to decide
        if n % 5 == 3:
            await app.reject(run_id, actor="you", comment="Too long, please shorten it", via="app")
        else:
            await app.approve(run_id, actor="you", via="app")
    await _settled(app, ids)
    stop.set()
    await worker
    app.ledger.close()
    _spread(home / "agentline.db", ids, rng)


async def _settled(app: object, ids: list[str]) -> None:
    for _ in range(600):
        states = {app.get_run(i).status for i in ids}  # type: ignore[attr-defined]
        if not states & {"pending", "running", "failed"}:
            return
        await asyncio.sleep(0.1)


def _spread(db: Path, ids: list[str], rng: random.Random) -> None:
    """Move the runs back in time, oldest first, over the last two weeks. This edits the demo's
    own database by hand: only ever a throwaway one."""
    con = sqlite3.connect(db)
    now = time.time()
    cols = {
        "runs": ("id", ["created_at", "updated_at"]),
        "executions": ("run_id", ["created_at", "started_at", "finished_at"]),
        "costs": ("run_id", ["at"]),
        "journal": ("run_id", ["at"]),
        "audit_log": ("run_id", ["at"]),
        "artifact_links": ("run_id", ["at"]),
    }
    n = len(ids)
    for i, run_id in enumerate(ids):
        age = (n - i - 1) / n * 14 * DAY + rng.uniform(300, 5000)
        base = con.execute("SELECT created_at FROM runs WHERE id = ?", (run_id,)).fetchone()[0]
        shift = now - age - base
        for table, (key, names) in cols.items():
            have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
            for c in names:
                if c in have:
                    con.execute(
                        f"UPDATE {table} SET {c} = {c} + ? WHERE {key} = ? AND {c} IS NOT NULL",
                        (shift, run_id),
                    )
    con.commit()
    con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m demo.studio", description=__doc__)
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--runs", type=int, default=30, help="example runs to make")
    ap.add_argument("--data", help="keep the data in this new, empty folder (default: temporary)")
    ap.add_argument("--open", action="store_true", help="open it in your browser")
    args = ap.parse_args(argv)
    if args.data:
        home = Path(args.data).resolve()
        if home.exists() and any(home.iterdir()):
            print(f"{home} isn't empty: name a new folder", file=sys.stderr)
            return 2
        home.mkdir(parents=True, exist_ok=True)
    else:
        home = Path(tempfile.mkdtemp(prefix="agentline-studio-demo-"))

    from demo.studio import fake_ai

    ai = fake_ai.start()
    _env(home)
    (home / "pipelines").mkdir()
    _config(home, ai.server_port)
    _pipelines(home / "pipelines")
    print(f"Making {args.runs} example runs in {home} ...", flush=True)
    asyncio.run(_seed(home, args.runs))
    ai.delay = (1.5, 4.0)  # from here on a step takes long enough to watch

    from agentline.cli import main as cli

    os.chdir(home)
    try:
        return cli(["serve", "--port", str(args.port), *(["--open"] if args.open else [])])
    finally:
        if not args.data:
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
