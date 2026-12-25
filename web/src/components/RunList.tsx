// The Runs panel (phase 81): titles first, search and filters, a pinned group and day headings,
// and tidying up (rename, pin, archive, several at once). Its logic is in lib/runList.ts.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { pipelineTitle } from "../lib/approvals";
import { dialogOpen, isTypingTarget } from "../lib/commands";
import { openCompare } from "../lib/compare";
import { saveBlob } from "../lib/download";
import { safeName } from "../lib/exports";
import { shownLists } from "../lib/lists";
import { onRunsChanged, runsChanged, toast } from "../lib/live";
import {
  EMPTY,
  NO_FILTER,
  SHOWS,
  addPage,
  archiveProblem,
  archivedWords,
  deletedWords,
  deleteQuestion,
  dayGroups,
  emptyWords,
  filterFromHash,
  isFiltered,
  refreshSize,
  refreshed,
  rowWhen,
  runSubtitle,
  runTitle,
  searchParams,
  setRunFilter,
  useRunFilter,
  type Listed,
  type RunFilter,
} from "../lib/runList";
import { formatTime, shownStatusOf } from "../lib/runs";
import { statusWord } from "../lib/words";
import type { RunRow } from "../types";
import { CompareDialog } from "./CompareDialog";
import { CollapseButton, SidePanel, panels } from "./Chrome";
import { Icon, StatusIcon } from "./Icon";
import { runAgain } from "./RunNext";
import { RowMenu } from "./RowMenu";
import { RenameForm } from "./RunRename";
import { ListLine, useLists } from "./ListsPage";
import { StartRunButton } from "./StartRun";
import "../styles/runs.css";

const POLL_MS = 5000;
const TYPING_MS = 200;

/** The list for a filter, kept fresh; `more` loads the next page. */
function useRunPages(filter: RunFilter) {
  const [list, setList] = useState<Listed>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const shown = useRef(list);
  shown.current = list;
  const turn = useRef(0); // an answer to an earlier filter is dropped
  const { q, show, pipeline } = filter;

  const load = useCallback(
    async (fresh: boolean) => {
      const mine = turn.current;
      const size = fresh ? refreshSize(EMPTY) : refreshSize(shown.current);
      try {
        const page = await api.searchRuns(searchParams({ q, show, pipeline }, size));
        if (mine !== turn.current) return;
        setList((l) => refreshed(fresh ? { ...EMPTY, pipelines: l.pipelines } : l, page));
        setError(null);
        setLoaded(true);
      } catch (e) {
        if (mine === turn.current) setError((e as Error).message);
      }
    },
    [q, show, pipeline],
  );

  const typed = useRef(q);
  useEffect(() => {
    turn.current += 1;
    const wait = typed.current === q ? 0 : TYPING_MS;
    typed.current = q;
    const first = setTimeout(() => void load(true), wait);
    const poll = setInterval(() => {
      if (!document.hidden) void load(false);
    }, POLL_MS);
    const now = () => void load(false);
    const off = onRunsChanged(now);
    document.addEventListener("visibilitychange", now);
    return () => {
      turn.current += 1;
      clearTimeout(first);
      clearInterval(poll);
      off();
      document.removeEventListener("visibilitychange", now);
    };
  }, [load, q]);

  const more = async () => {
    const mine = turn.current;
    setLoadingMore(true);
    try {
      const page = await api.searchRuns(searchParams({ q, show, pipeline }, undefined, shown.current.next));
      if (mine === turn.current) setList((l) => addPage(l, page));
    } catch (e) {
      if (mine === turn.current) setError((e as Error).message);
    } finally {
      setLoadingMore(false);
    }
  };
  return { list, error, loaded, more, loadingMore };
}

export function RunList({ selected, onSelect }: { selected?: string; onSelect: (id: string) => void }) {
  const filter = useRunFilter();
  const { list, error, loaded, more, loadingMore } = useRunPages(filter);
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [renaming, setRenaming] = useState<string | null>(null);
  const [comparing, setComparing] = useState<RunRow | null>(null);
  const [busy, setBusy] = useState(false);
  const search = useRef<HTMLInputElement>(null);
  const lists = shownLists(useLists());

  // #/runs?q=… (a link, or the Chat) sets the filter; the address then goes back to plain
  useEffect(() => {
    const on = () => {
      const f = filterFromHash(window.location.hash);
      if (!f) return;
      setRunFilter(f);
      panels.set("runs", false);
      window.location.replace("#/runs");
    };
    on();
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      if (isTypingTarget(document.activeElement) || dialogOpen()) return;
      e.preventDefault();
      panels.set("runs", false);
      requestAnimationFrame(() => search.current?.focus());
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  // on a phone the panel folds: open to pick a run, out of the way once one is open
  const reading = Boolean(selected && selected !== "new");
  useEffect(() => {
    if (panels.isNarrow()) panels.set("runs", reading);
  }, [reading, selected]);

  const archivedView = filter.show === "archived";
  const stopPicking = () => {
    setPicking(false);
    setPicked(new Set());
  };
  const change = (c: Partial<RunFilter>) => {
    setPicked(new Set()); // never archive a run that is no longer in view
    setRunFilter(c);
  };
  const archive = async (ids: string[], archived: boolean) => {
    setBusy(true);
    try {
      const r = await api.archiveRuns(ids, archived);
      toast(archivedWords(r.changed.length, r.skipped, archived), r.changed.length ? "neutral" : "error");
      stopPicking();
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  const remove = async (ids: string[], title = "") => {
    if (!window.confirm(deleteQuestion(ids.length, title))) return;
    setBusy(true);
    try {
      const r = await api.deleteRuns(ids);
      toast(deletedWords(r.deleted.length, r.skipped), r.deleted.length ? "neutral" : "error");
      stopPicking();
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  const saveTable = async (ids: string[]) => {
    setBusy(true);
    try {
      const r = await api.runsTable(ids);
      await saveBlob(new Blob([r.csv], { type: "text/csv;charset=utf-8" }), `${safeName(r.name, "results")}.csv`);
      if (r.left_out) toast(r.left_out === 1 ? "One run has no finished result, so it isn't in the file." : `${r.left_out} runs have no finished result, so they aren't in the file.`);
      stopPicking();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  const pickedTitle = picked.size === 1 ? [...list.pinned, ...list.runs].filter((r) => picked.has(r.id)).map(runTitle)[0] ?? "this run" : "";
  const pin = async (r: RunRow) => {
    try {
      await api.editRun(r.id, { pinned: !r.pinned });
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const row = (r: RunRow, grouped: boolean) => (
    <Row
      key={r.id}
      r={r}
      when={rowWhen(r, grouped)}
      on={r.id === selected}
      renaming={renaming === r.id}
      picked={picking ? picked.has(r.id) : null}
      onOpen={() => onSelect(r.id)}
      onPick={() =>
        setPicked((s) => {
          const next = new Set(s);
          if (!next.delete(r.id)) next.add(r.id);
          return next;
        })
      }
      onRename={(on) => setRenaming(on ? r.id : null)}
      onAgain={() => void runAgain(r.id)}
      onCompare={() => setComparing(r)}
      onPin={() => void pin(r)}
      onArchive={() => void archive([r.id], !r.archived)}
      onDelete={() => void remove([r.id], runTitle(r))}
    />
  );
  const none = loaded && !list.runs.length && !list.pinned.length && (isFiltered(filter) || !lists.length);
  const filtered = isFiltered(filter);
  return (
    <SidePanel name="runs" side="left" label="Runs" className="list run-list">
      <div className="run-list-top">
        <div className="list-head">
          <h4>Runs</h4>
          <StartRunButton onStarted={(id) => onSelect(id)} />
          <CollapseButton name="runs" side="left" label="Runs" />
        </div>
        <div className="run-find">
          <div className="run-search">
            <Icon name="search" />
            <input
              ref={search}
              type="text"
              role="searchbox"
              value={filter.q}
              placeholder="Search runs"
              aria-label="Search runs by name, input or result"
              title="Search by name, input or result (press / to jump here)"
              onChange={(e) => change({ q: e.target.value })}
              onKeyDown={(e) => {
                if (e.key !== "Escape") return;
                if (filter.q) change({ q: "" });
                else e.currentTarget.blur();
              }}
            />
            {filter.q && (
              <button
                type="button"
                className="icon-btn"
                aria-label="Clear the search"
                onClick={() => {
                  change({ q: "" });
                  search.current?.focus();
                }}
              >
                <Icon name="x" />
              </button>
            )}
          </div>
          <div className="run-filters">
            <select value={filter.show} onChange={(e) => change({ show: e.target.value })} aria-label="Show runs that are">
              {SHOWS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
            {(list.pipelines.length > 1 || filter.pipeline) && (
              <select value={filter.pipeline} onChange={(e) => change({ pipeline: e.target.value })} aria-label="Show runs of">
                <option value="">All pipelines</option>
                {[...new Set([...list.pipelines, ...(filter.pipeline ? [filter.pipeline] : [])])].map((p) => (
                  <option key={p} value={p}>
                    {pipelineTitle(p)}
                  </option>
                ))}
              </select>
            )}
            {!picking && !none && (
              <button type="button" className="link small" onClick={() => setPicking(true)}>
                Select
              </button>
            )}
          </div>
          {picking && (
            <div className="run-picking" role="group" aria-label="Selected runs">
              <span className="small" aria-live="polite">
                {picked.size ? `${picked.size} selected` : "Tick the runs"}
              </span>
              <button
                type="button"
                disabled={picked.size !== 2}
                title={picked.size === 2 ? undefined : "Tick two runs"}
                onClick={() => {
                  const [a, b] = [...picked];
                  stopPicking();
                  openCompare(a, b);
                }}
              >
                Compare
              </button>
              <button type="button" disabled={!picked.size || busy} title="One spreadsheet file with the results of these runs" onClick={() => void saveTable([...picked])}>
                Save as table
              </button>
              <button
                type="button"
                disabled={!picked.size || busy}
                onClick={() => void archive([...picked], !archivedView)}
              >
                {archivedView ? "Bring back" : "Archive"}
              </button>
              <button type="button" className="danger" disabled={!picked.size || busy} onClick={() => void remove([...picked], pickedTitle)}>
                Delete
              </button>
              <button type="button" className="link small" onClick={stopPicking}>
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {!loaded && !error && <p className="muted pad">Loading…</p>}
      {none && !error && (
        <div className="run-none pad" role="status">
          <p className="muted">{emptyWords(filter, list.catchingUp)}</p>
          {filtered && (
            <p className="row">
              <button type="button" onClick={() => change(NO_FILTER)}>
                Clear
              </button>
              {filter.q.trim() && !archivedView && (
                <button type="button" className="link" onClick={() => change({ show: "archived" })}>
                  Search archived runs
                </button>
              )}
            </p>
          )}
        </div>
      )}
      {!none && filter.q.trim() && list.catchingUp && (
        <p className="muted small pad" role="status">
          Older runs are still being read; more may show up.
        </p>
      )}
      {!filtered && lists.length > 0 && (
        <section aria-label="Lists" className="run-lists">
          <h5 className="run-day">
            Lists <a href="#/lists">All lists</a>
          </h5>
          <ul>
            {lists.map((l) => (
              <ListLine key={l.id} l={l} />
            ))}
          </ul>
        </section>
      )}
      {list.pinned.length > 0 && (
        <section aria-label="Pinned">
          <h5 className="run-day">
            <Icon name="pin" /> Pinned
          </h5>
          {list.pinned.map((r) => row(r, false))}
        </section>
      )}
      {dayGroups(list.runs).map((g) => (
        <section key={g.key} aria-label={g.label}>
          <h5 className="run-day">{g.label}</h5>
          {g.rows.map((r) => row(r, true))}
        </section>
      ))}
      {list.next && (
        <button type="button" className="run-more-btn" disabled={loadingMore} onClick={() => void more()}>
          {loadingMore ? "Loading…" : "Show more"}
        </button>
      )}
      {comparing && <CompareDialog run={comparing} onClose={() => setComparing(null)} />}
    </SidePanel>
  );
}

function Row({
  r,
  when,
  on,
  renaming,
  picked,
  onOpen,
  onPick,
  onRename,
  onAgain,
  onCompare,
  onPin,
  onArchive,
  onDelete,
}: {
  r: RunRow;
  when: string;
  on: boolean;
  renaming: boolean;
  /** null: not selecting */
  picked: boolean | null;
  onOpen: () => void;
  onPick: () => void;
  onRename: (on: boolean) => void;
  onAgain: () => void;
  onCompare: () => void;
  onPin: () => void;
  onArchive: () => void;
  onDelete: () => void;
}) {
  const title = runTitle(r);
  const status = shownStatusOf(r);
  const problem = archiveProblem(r);
  if (renaming) return <RenameForm id={r.id} title={r.named ? r.title : title} onDone={() => onRename(false)} />;
  const words = (
    <>
      <span className="grow">
        <span className="run-title" title={title}>
          {title}
        </span>
        <span className="run-sub muted small" title={formatTime(r.created_at)}>
          {runSubtitle(r, when)}
        </span>
      </span>
      <span className="run-state small muted">{statusWord(status)}</span>
    </>
  );
  if (picked !== null)
    return (
      <label className={`run-row picking ${picked ? "on" : ""}`}>
        <span className="run-open">
          <input type="checkbox" checked={picked} onChange={onPick} />
          {words}
        </span>
      </label>
    );
  return (
    <div className={`run-row ${on ? "on" : ""}`}>
      <button type="button" className="run-open" aria-current={on ? "true" : undefined} onClick={onOpen}>
        <StatusIcon s={status} />
        {words}
      </button>
      <RunMenu r={r} title={title} problem={problem} onRename={() => onRename(true)} onAgain={onAgain} onCompare={onCompare} onPin={onPin} onArchive={onArchive} onDelete={onDelete} />
    </div>
  );
}

/** Rename, compare, pin, archive and delete for one run: the row's "…" menu, also in the run header. */
export function RunMenu({
  r,
  title,
  problem,
  onRename,
  onAgain,
  onCompare,
  onPin,
  onArchive,
  onDelete,
}: {
  r: Pick<RunRow, "pinned" | "archived">;
  title: string;
  problem: string | null;
  onRename: () => void;
  onAgain: () => void;
  onCompare: () => void;
  onPin: () => void;
  onArchive: () => void;
  onDelete: () => void;
}) {
  return (
    <RowMenu
      title={title}
      what="Run again, rename, compare, pin, archive or delete"
      note={problem}
      items={[
        { icon: "again", label: "Run again…", pick: onAgain },
        { icon: "edit", label: "Rename", pick: onRename },
        { icon: "compare", label: "Compare with…", pick: onCompare },
        ...(r.archived ? [] : [{ icon: "pin" as const, label: r.pinned ? "Unpin" : "Pin to the top", pick: onPin }]),
        { icon: "archive", label: r.archived ? "Bring back" : "Archive", pick: onArchive, off: problem !== null },
        { icon: "trash", label: "Delete for good…", pick: onDelete, off: problem !== null },
      ]}
    />
  );
}
