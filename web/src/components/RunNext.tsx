// What to do with a finished run (phase 125): start it again with the same answers, or hand its
// result to another pipeline. Both open Start a run, filled in; nothing starts by itself.
import { useState } from "react";
import { api } from "../api";
import { handFiles } from "../lib/lists";
import { toast } from "../lib/live";
import { resultSources, valueToText } from "../lib/result";
import { runTitle } from "../lib/runList";
import { answersOf, startWith } from "../lib/startWith";
import type { RunDetail } from "../types";
import { Icon } from "./Icon";
import { loadParts } from "./RunResult";

/** "Run again…" from a menu, where only the run's id is at hand. */
export async function runAgain(id: string): Promise<void> {
  try {
    openAgain(await api.run(id));
  } catch (e) {
    toast((e as Error).message, "error");
  }
}

/** Every finished result of a list, for one run of another pipeline. */
export async function handOnList(id: string): Promise<void> {
  const r = await api.listTogether(id);
  startWith({ from: r.title, text: r.text, results: r.results });
}

/** "Run again" of a list: Run a list, filled in. */
export async function openListAgain(id: string): Promise<void> {
  const again = await api.listAgain(id);
  handFiles({ pipeline: again.pipeline, files: [], again });
  window.location.hash = `#/lists/new?pipeline=${encodeURIComponent(again.pipeline)}`;
}

function openAgain(detail: RunDetail): void {
  const payload = answersOf(detail.run.payload);
  if (payload) startWith({ from: runTitle(detail.run), pipeline: detail.run.flow, payload });
  else toast("This run's input can't be filled in again.", "error");
}

export function RunNext({ detail }: { detail: RunDetail }) {
  const [busy, setBusy] = useState(false);
  const sources = detail.run.status === "done" ? resultSources(detail) : [];
  const hand = async () => {
    setBusy(true);
    try {
      const parts = await loadParts(detail, sources);
      if (parts.some((p) => p.truncated)) return toast("This result is too long to hand on. Save it as a file instead.", "error");
      const text = parts.map((p) => (p.title ? `## ${p.title}\n\n${valueToText(p.value)}` : valueToText(p.value))).join("\n\n");
      startWith({ from: runTitle(detail.run), text });
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="row run-next">
      <button type="button" onClick={() => openAgain(detail)} title="Opens Start a run with the same answers">
        <Icon name="again" /> Run again
      </button>
      {sources.length > 0 && (
        <button type="button" disabled={busy} onClick={() => void hand()} title="Opens Start a run with this result filled in">
          <Icon name="send" /> Use in another pipeline
        </button>
      )}
    </div>
  );
}
