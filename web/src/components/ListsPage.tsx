// Lists (spec 021): #/lists shows them all, #/lists/new starts one, #/lists/<id> is one list: how
// far it is, a row per run, and the way from one answer that waits for approval to the next.
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { api } from "../api";
import { ago } from "../lib/approvals";
import { saveBlob } from "../lib/download";
import { docxBlocks, onePageEach } from "../lib/exports";
import { onRunsChanged, runsChanged, toast } from "../lib/live";
import { SHOW_ROWS, countsText, filterRows, handedTimes, listStatus, nextWaiting, onHanded, type ListPage, type ListRow, type ListSummary } from "../lib/lists";
import { valueToText } from "../lib/result";
import { formatCost, formatTime } from "../lib/runs";
import { pipelineTitle } from "../lib/titles";
import type { ListRef } from "../types";
import { Icon, Status } from "./Icon";
import { Menu } from "./Menu";
import { RunAList } from "./RunAList";
import { handOnList, openListAgain } from "./RunNext";
import "../styles/lists.css";

const POLL_MS = 4000;

/** Load now, every few seconds while the page shows, and after a change made here. */
function useFresh<T>(load: () => Promise<T>): { data: T | null; error: string | null; set: (v: T) => void } {
  const [data, set] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    const get = () => {
      load()
        .then((v) => {
          if (!live) return;
          set(v);
          setError(null);
        })
        .catch((e: Error) => live && setError(e.message));
    };
    get();
    const t = setInterval(() => !document.hidden && get(), POLL_MS);
    const off = onRunsChanged(get);
    return () => {
      live = false;
      clearInterval(t);
      off();
    };
  }, [load]);
  return { data, error, set };
}

const allLists = () => api.lists().then((r) => r.lists);

/** Every list, kept fresh; empty until loaded. */
export function useLists(): ListSummary[] {
  return useFresh(allLists).data ?? [];
}

export function ListsPage({ id, pipeline }: { id?: string; pipeline?: string }) {
  const handed = useSyncExternalStore(onHanded, handedTimes);
  return (
    <div className="page">
      <div className="page-body home lists">
        {id === "new" ? <RunAList key={`${handed} ${pipeline ?? ""}`} pipeline={pipeline} /> : id ? <OneList key={id} id={id} /> : <AllLists />}
      </div>
    </div>
  );
}

function AllLists() {
  const { data, error } = useFresh(allLists);
  return (
    <>
      <header className="list-head-line">
        <h1>Lists</h1>
        {!!data?.length && (
          <a className="button-link primary" href="#/lists/new">
            <Icon name="plus" /> Run a list
          </a>
        )}
      </header>
      {error && <p className="issue">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && !data.length && (
        <div className="empty-state">
          <h2>Do the same for many things at once</h2>
          <p className="muted">
            Give a pipeline a spreadsheet or a pasted list, and it runs once for every row: a reply to each message, a
            text for each product.
          </p>
          <a className="button-link primary" href="#/lists/new">
            Run a list
          </a>
        </div>
      )}
      {!!data?.length && (
        <ul className="list-all">
          {data.map((l) => (
            <ListLine key={l.id} l={l} />
          ))}
        </ul>
      )}
    </>
  );
}

/** A list in one line: on this page, Today and the Runs panel. */
export function ListLine({ l }: { l: ListSummary }) {
  const s = listStatus(l);
  return (
    <li className="list-line">
      <span className="grow">
        <a href={`#/lists/${l.id}`}>{l.title}</a>
        <span className="muted small" title={formatTime(l.created_at)}>
          {pipelineTitle(l.flow)} · {countsText(l.counts)} · {ago(l.created_at)}
        </span>
      </span>
      <Status s={s.s}>{s.word}</Status>
    </li>
  );
}

function OneList({ id }: { id: string }) {
  const load = useCallback(() => api.list(id), [id]);
  const { data: l, error, set } = useFresh(load);
  const [show, setShow] = useState("");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  if (!l) return error ? <p className="issue">{error}</p> : <p className="muted">Loading…</p>;
  const act = async (what: "pause" | "resume" | "stop" | "retry", done: string) => {
    setBusy(true);
    try {
      set(await api.listDo(id, what));
      toast(done, "neutral");
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
      setAsking(false);
    }
  };
  const save = async (kind: "xlsx" | "docx" | "zip") => {
    setSaving(true);
    try {
      let blob: Blob;
      if (kind === "xlsx") blob = await api.listExcel(id);
      else {
        const docs = (await api.listResults(id)).results.map((r) => ({ name: r.name, text: valueToText(r.value) }));
        blob = kind === "docx" ? await api.docx(onePageEach(docs)) : await api.docxZip(docs.map((d) => ({ name: d.name, blocks: docxBlocks(d.text) })));
      }
      await saveBlob(blob, `${l.title.replace(/[\\/:*?"<>|]+/g, " ").trim() || "list"}.${kind}`);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  const c = l.counts;
  const s = listStatus(l);
  const open = c.total - c.left_out;
  const ended = c.done + c.failed + c.rejected + c.cancelled;
  const first = l.waiting[0];
  const rows = filterRows(l.rows, show);
  return (
    <>
      <p className="small">
        <a href="#/lists">Lists</a>
      </p>
      <header className="list-head-line">
        <div>
          <h1>{l.title}</h1>
          <span className="muted small">
            {pipelineTitle(l.flow)} · started {ago(l.created_at)} · {formatCost(l.cost_usd)}
            {ended < open && " so far"}
          </span>
        </div>
        <Status s={s.s} pill>
          {s.word}
        </Status>
      </header>
      <div className="list-progress">
        <progress value={ended} max={Math.max(1, open)} aria-label="Rows that ended" />
        <p role="status">
          {countsText(c)}
          {c.queued > 0 && <span className="muted"> · {c.queued} not started yet</span>}
          {c.left_out > 0 && <span className="muted"> · {c.left_out} left out</span>}
        </p>
      </div>
      {l.note && (
        <p className="list-note" role="alert">
          <Icon name="alert" /> {l.note}
        </p>
      )}
      <div className="row list-actions">
        {first && (
          <a className="button-link primary" href={`#/runs/${first.run_id}`}>
            {l.waiting.length === 1 ? "Read and decide the one that waits" : `Go through the ${l.waiting.length} that wait for you`}
          </a>
        )}
        {l.state === "paused" && (
          <button type="button" className={first ? "" : "primary"} disabled={busy} onClick={() => void act("resume", "The list goes on.")}>
            Go on
          </button>
        )}
        {l.state === "active" && !l.stopped && c.queued > 0 && (
          <button type="button" disabled={busy} onClick={() => void act("pause", "Paused. Runs that have started go on.")}>
            Pause
          </button>
        )}
        {c.failed > 0 && !l.stopped && (
          <button type="button" disabled={busy} onClick={() => void act("retry", "Trying the failed ones again.")}>
            Try the failed again
          </button>
        )}
        {c.queued > 0 && !l.stopped && !asking && (
          <button type="button" disabled={busy} onClick={() => setAsking(true)}>
            Stop the list
          </button>
        )}
        {asking && (
          <span className="list-ask" role="group" aria-label="Stop the list?">
            {c.queued} won't start, and you can't undo this.
            <button type="button" className="danger" disabled={busy} onClick={() => void act("stop", "Stopped. Runs that have started go on.")}>
              Stop it
            </button>
            <button type="button" onClick={() => setAsking(false)}>
              Keep going
            </button>
          </span>
        )}
        <Menu
          icon="download"
          label={saving ? "Saving…" : "Save"}
          name="Save the list as"
          disabled={saving || (!ended && !c.needs_you)}
          items={() => [
            { label: "Excel file, all rows", note: ".xlsx", run: () => void save("xlsx") },
            ...(c.done > 0
              ? [
                  { label: "Word document, a page each", note: ".docx", title: "The finished results, each on its own page: to print or read", run: () => void save("docx") },
                  { label: "A Word file for each", note: ".zip", title: "The finished results, each in a file of its own: to send", run: () => void save("zip") },
                ]
              : []),
          ]}
        />
        {(l.state === "done" || l.state === "stopped") && (
          <button
            type="button"
            title="Opens Run a list with the same rows and answers"
            onClick={() => void openListAgain(id).catch((e: Error) => toast(e.message, "error"))}
          >
            <Icon name="again" /> Run again
          </button>
        )}
        {c.done > 0 && (
          <button
            type="button"
            title="Opens Start a run with all finished results filled in, for one answer from all of them"
            onClick={() => void handOnList(id).catch((e: Error) => toast(e.message, "error"))}
          >
            <Icon name="send" /> Use the results in another pipeline
          </button>
        )}
      </div>
      <div className="list-filter">
        <label>
          Show{" "}
          <select value={show} onChange={(e) => setShow(e.target.value)}>
            {SHOW_ROWS.map((x) => (
              <option key={x.value} value={x.value}>
                {x.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {rows.length ? (
        <ul className="list-rows">
          {rows.map((r) => (
            <RowLine key={r.row} r={r} columns={l.columns} />
          ))}
        </ul>
      ) : (
        <p className="muted">No row is like that.</p>
      )}
    </>
  );
}

function RowLine({ r, columns }: { r: ListRow; columns: string[] }) {
  const given = r.cells.filter(Boolean).join(" · ");
  const name = r.title || given || `Row ${r.row}`;
  return (
    <li>
      <span className="list-n muted small">{r.row}</span>
      <span className="grow">
        {r.run_id ? <a href={`#/runs/${r.run_id}`}>{name}</a> : <span>{name}</span>}
        {given && given !== name && (
          <span className="muted small list-given" title={columns.map((c, i) => `${c}: ${r.cells[i] ?? ""}`).join("\n")}>
            {given}
          </span>
        )}
        {r.error && <span className="small list-why">{r.error}</span>}
        {r.note && <span className="small list-why">{r.note}</span>}
      </span>
      {r.state === "queued" ? (
        <Status s="pending">Not started</Status>
      ) : r.state === "left-out" ? (
        <Status s="skipped">Left out</Status>
      ) : (
        <Status s={r.limit_wait ? "limit-wait" : r.status === "failed" ? "running" : (r.status ?? "pending")} />
      )}
    </li>
  );
}

/** On a run a list started: which list, and the next answer that waits. */
export function ListStrip({ list, run }: { list: ListRef; run: string }) {
  const load = useCallback(() => api.list(list.id), [list.id]);
  const { data } = useFresh<ListPage>(load);
  const next = data && nextWaiting(data.waiting, list.row, run);
  return (
    <nav className="list-strip" aria-label="This run's list">
      <span>
        Row {list.row} of the list <a href={`#/lists/${list.id}`}>{list.title}</a>
        {data && <span className="muted small"> · {countsText(data.counts)}</span>}
      </span>
      {next && (
        <a className="button-link" href={`#/runs/${next.run_id}`}>
          Next one waiting
        </a>
      )}
    </nav>
  );
}
