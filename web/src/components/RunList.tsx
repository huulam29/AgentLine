// The Runs panel (phase 81): titles first, search and filters, a pinned group and day headings,
// and tidying up (rename, pin, archive, several at once). Its logic is in lib/runList.ts.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { pipelineTitle } from "../lib/approvals";
import { dialogOpen, isTypingTarget } from "../lib/commands";
import { openCompare } from "../lib/compare";
import { onRunsChanged, runsChanged, toast } from "../lib/live";
import {
  EMPTY,
  NO_FILTER,
  SHOWS,
  addPage,
  archiveProblem,
  archivedWords,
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
import { RenameForm } from "./RunRename";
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
      onCompare={() => setComparing(r)}
      onPin={() => void pin(r)}
      onArchive={() => void archive([r.id], !r.archived)}
    />
  );
  const none = loaded && !list.runs.length && !list.pinned.length;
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
                {picked.size ? `${picked.size} selected` : "Tick two runs to compare, or any to archive"}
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
              <button
                type="button"
                disabled={!picked.size || busy}
                onClick={() => void archive([...picked], !archivedView)}
              >
                {archivedView ? "Bring back" : "Archive"}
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
  onCompare,
  onPin,
  onArchive,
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
  onCompare: () => void;
  onPin: () => void;
  onArchive: () => void;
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
      <RunMenu r={r} title={title} problem={problem} onRename={() => onRename(true)} onCompare={onCompare} onPin={onPin} onArchive={onArchive} />
    </div>
  );
}

/** Rename, compare, pin and archive for one run: the row's "…" menu, also in the run header. */
export function RunMenu({
  r,
  title,
  problem,
  onRename,
  onCompare,
  onPin,
  onArchive,
}: {
  r: Pick<RunRow, "pinned" | "archived">;
  title: string;
  problem: string | null;
  onRename: () => void;
  onCompare: () => void;
  onPin: () => void;
  onArchive: () => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    const down = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", down, true);
    return () => document.removeEventListener("pointerdown", down, true);
  }, [open]);
  const close = () => {
    setOpen(false);
    toggle.current?.focus();
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      return close();
    }
    if (e.key === "Tab") return setOpen(false);
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = [...(box.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])];
    const i = items.indexOf(document.activeElement as HTMLElement);
    items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
  };
  const pick = (fn: () => void) => () => {
    close();
    fn();
  };
  return (
    <span className="run-menu" ref={box} onKeyDown={open ? keys : undefined}>
      <button
        type="button"
        ref={toggle}
        className="icon-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Rename, compare, pin or archive ${title}`}
        title="Rename, compare, pin or archive"
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="more" />
      </button>
      {open && (
        <span className="run-menu-list" role="menu" aria-label={title}>
          <button type="button" role="menuitem" onClick={pick(onRename)}>
            <Icon name="edit" /> Rename
          </button>
          <button type="button" role="menuitem" onClick={pick(onCompare)}>
            <Icon name="compare" /> Compare with…
          </button>
          {!r.archived && (
            <button type="button" role="menuitem" onClick={pick(onPin)}>
              <Icon name="pin" /> {r.pinned ? "Unpin" : "Pin to the top"}
            </button>
          )}
          <button
            type="button"
            role="menuitem"
            aria-disabled={problem !== null}
            onClick={problem ? undefined : pick(onArchive)}
          >
            <Icon name="archive" /> {r.archived ? "Bring back" : "Archive"}
          </button>
          {problem && <span className="run-menu-note small muted">{problem}</span>}
        </span>
      )}
    </span>
  );
}
