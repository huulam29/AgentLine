// The first page (phase 88): what needs you, what is going on, what comes next, and a way to start.
// Until something has run or is planned, it's the Pipelines page, where a first run begins.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, type Approval } from "../api";
import { ago, pipelineTitle, promptSummary, waitingFor } from "../lib/approvals";
import { onRunsChanged } from "../lib/live";
import { PAGE, runLabel, runTitle, searchParams, NO_FILTER } from "../lib/runList";
import { formatTime, shownStatusOf } from "../lib/runs";
import { blockedText, capitalize, sentenceOf, whenText } from "../lib/schedules";
import { FINISHED, GOING, comingUp, headline, needing, sortRuns, toStart, type Today } from "../lib/today";
import type { ListRef, PipelineSummary, RunRow } from "../types";
import { startRun } from "./Home";
import { Icon, Status } from "./Icon";
import { ListLine } from "./ListsPage";
import { useSchedules } from "./ScheduleLine";
import "../styles/today.css";

const REFRESH_MS = 5000;
const of = (statuses: string[], limit: number) => {
  const p = new URLSearchParams(searchParams(NO_FILTER, limit));
  p.set("status", statuses.join(","));
  p.set("lists", "apart");
  return api.searchRuns(p.toString()).then((r) => {
    const pinned = new Set(r.pinned.map((x) => x.id));
    return [...r.pinned, ...r.runs.filter((x) => !pinned.has(x.id))].sort((a, b) => b.updated_at - a.updated_at);
  });
};

export function TodayPage({
  pipelines,
  loaded,
  problems,
  fallback,
}: {
  pipelines: PipelineSummary[];
  loaded: boolean;
  /** open problems */
  problems: number;
  /** shown while nothing has ever run or been planned */
  fallback: ReactNode;
}) {
  const [today, setToday] = useState<Today | null>(null);
  const [latest, setLatest] = useState<RunRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const schedules = useSchedules();
  const [noBackup, setNoBackup] = useState(false);
  useEffect(() => {
    void api.dailyBackup().then((b) => setNoBackup(b.late), () => undefined);
  }, []);
  const load = useCallback(
    () =>
      Promise.all([api.approvals(), of([...GOING, "waiting", "needs-review"], PAGE), of(FINISHED, 6), api.latestRuns(), api.lists()])
        .then(([approvals, unfinished, finished, last, lists]) => {
          setToday(sortRuns(approvals, unfinished, finished.slice(0, 6), lists.lists));
          setLatest(last.runs);
          setError(null);
        })
        .catch((e: Error) => setError(e.message)),
    [],
  );
  useEffect(() => {
    void load();
    const t = setInterval(() => !document.hidden && void load(), REFRESH_MS);
    const shown = () => !document.hidden && void load();
    document.addEventListener("visibilitychange", shown);
    const off = onRunsChanged(() => void load());
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", shown);
      off();
    };
  }, [load]);

  if (!today || !loaded) {
    return (
      <div className="page">
        <div className="toolbar">
          <strong>Today</strong>
        </div>
        <div className="page-body home">{error ? <p className="issue">{error}</p> : <p className="muted">Loading…</p>}</div>
      </div>
    );
  }
  const next = comingUp(schedules.rows);
  const quiet = !latest.length && !today.asked.length && !today.lists.length && !today.halted.length && !today.going.length && !today.stuck.length && !today.finished.length;
  if (quiet && schedules.loaded && !schedules.rows.length) return <>{fallback}</>;
  const needs = needing(today) + problems + (noBackup ? 1 : 0);
  return (
    <div className="page">
      <div className="page-body home today">
        <header className="today-head">
          <h1>{headline(today, problems + (noBackup ? 1 : 0))}</h1>
          <button type="button" className={needs ? "" : "primary"} onClick={() => startRun()}>
            <Icon name="plus" />
            Start a run
          </button>
        </header>
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        {needs > 0 && (
          <section aria-label="Needs you" className="today-needs">
            <ul>
              {today.asked.map((g) => (g.kind === "one" ? <Asked key={g.a.execution_id} a={g.a} /> : <AskedList key={g.list.id} list={g.list} all={g.all} />))}
              {today.halted.map((l) => (
                <li key={l.id} className="today-ask">
                  <Icon name="alert" />
                  <span className="grow">
                    <a href={`#/lists/${l.id}`}>{l.title}</a>
                    <span className="muted small">{l.note ?? "Some of its runs are stopped until you say how to go on"}</span>
                  </span>
                  <a className="button-link" href={`#/lists/${l.id}`} aria-label={`Look at the list ${l.title}`}>
                    Look
                  </a>
                </li>
              ))}
              {today.stuck.map((r) => (
                <li key={r.id} className="today-ask">
                  <Icon name="alert" />
                  <span className="grow">
                    <a href={`#/runs/${r.id}`}>{runTitle(r)}</a>
                    <span className="muted small">Stopped until you say how to go on</span>
                  </span>
                  <a className="button-link" href={`#/runs/${r.id}`} aria-label={`Look at ${runTitle(r)}`}>
                    Look
                  </a>
                </li>
              ))}
              {problems > 0 && (
                <li className="today-ask">
                  <Icon name="alert" />
                  <span className="grow">
                    <a href="#/problems">{problems === 1 ? "One problem to fix" : `${problems} problems to fix`}</a>
                    <span className="muted small">Something in a pipeline didn't work</span>
                  </span>
                  <a className="button-link" href="#/problems" aria-label="Open Problems">
                    Look
                  </a>
                </li>
              )}
              {noBackup && (
                <li className="today-ask">
                  <Icon name="alert" />
                  <span className="grow">
                    <a href="#/settings?tab=general">No backup for two days</a>
                    <span className="muted small">The daily backup can't be saved in its folder</span>
                  </span>
                  <a className="button-link" href="#/settings?tab=general" aria-label="Open the backup settings">
                    Look
                  </a>
                </li>
              )}
            </ul>
          </section>
        )}
        <div className="today-columns">
          <div>
            {today.going.length + today.lists.length > 0 && (
              <Part title="In progress" more={today.going.length > 5 ? { href: "#/runs?show=going", text: "See all" } : undefined}>
                {today.lists.map((l) => (
                  <ListLine key={l.id} l={l} />
                ))}
                {today.going.slice(0, 5).map((r) => (
                  <RunLine key={r.id} r={r} when={`started ${ago(r.created_at)}`} at={r.created_at} />
                ))}
              </Part>
            )}
            <Part title="Finished lately" more={{ href: "#/runs", text: "All runs" }}>
              {today.finished.map((r) => (
                <RunLine key={r.id} r={r} when={ago(r.updated_at)} at={r.updated_at} />
              ))}
              {!today.finished.length && <li className="muted today-none">Results show here once a run ends.</li>}
            </Part>
          </div>
          <div>
            <Part title="Start something" more={{ href: "#/pipelines", text: "All pipelines" }}>
              {toStart(pipelines, latest).map((p) => (
                <li key={p.name} className="today-line">
                  <a className="grow" href={`#/pipelines/${p.name}`}>
                    {pipelineTitle(p.pipeline ?? p.name)}
                  </a>
                  <button type="button" aria-label={`Run ${pipelineTitle(p.pipeline ?? p.name)}`} onClick={() => startRun(p.pipeline ?? undefined)}>
                    Run
                  </button>
                </li>
              ))}
              {!pipelines.length && <li className="muted today-none">No pipelines yet.</li>}
            </Part>
            <Part title="Coming up" more={schedules.rows.length ? { href: "#/scheduled", text: "Scheduled" } : undefined}>
              {next.map(({ row, at }) => (
                <li key={`${row.name}-${at}`} className="today-line" title={sentenceOf(row)}>
                  <span className="grow">
                    <a href={`#/pipelines/${row.name}`}>{pipelineTitle(row.pipeline)}</a>
                    {blockedText(row) && <Status s="needs-review">{blockedText(row) ?? ""}</Status>}
                  </span>
                  <span className="muted small">{capitalize(whenText(at))}</span>
                </li>
              ))}
              {schedules.loaded && !next.length && (
                <li className="today-none muted">
                  Nothing is planned. <a href="#/scheduled?new">Run a pipeline on a schedule</a>
                </li>
              )}
            </Part>
          </div>
        </div>
      </div>
    </div>
  );
}

function Part({ title, more, children }: { title: string; more?: { href: string; text: string }; children: ReactNode }) {
  return (
    <section aria-label={title} className="today-part">
      <div className="today-part-head">
        <h2>{title}</h2>
        {more && (
          <a className="small" href={more.href}>
            {more.text}
          </a>
        )}
      </div>
      <ul>{children}</ul>
    </section>
  );
}

function Asked({ a }: { a: Approval }) {
  const title = runTitle({ flow: a.pipeline, title: a.title, number: a.number });
  return (
    <li className="today-ask">
      <Icon name="gate" />
      <span className="grow">
        <a href={`#/runs/${a.run_id}`}>{title}</a>
        <span className="muted small">
          {promptSummary(a.prompt)} · {waitingFor(a.waiting_since)}
        </span>
      </span>
      <a className="button-link" href={`#/runs/${a.run_id}`} aria-label={`Read and decide: ${title}`}>
        Read and decide
      </a>
    </li>
  );
}

function AskedList({ list, all }: { list: ListRef; all: Approval[] }) {
  return (
    <li className="today-ask">
      <Icon name="gate" />
      <span className="grow">
        <a href={`#/lists/${list.id}`}>{list.title}</a>
        <span className="muted small">
          {all.length === 1 ? "One answer of this list waits" : `${all.length} answers of this list wait`}
        </span>
      </span>
      <a className="button-link" href={`#/runs/${all[0].run_id}`} aria-label={`Go through the list ${list.title}`}>
        {all.length === 1 ? "Read and decide" : "Go through them"}
      </a>
    </li>
  );
}

function RunLine({ r, when, at }: { r: RunRow; when: string; at: number }) {
  return (
    <li className="today-line">
      <span className="grow">
        <a href={`#/runs/${r.id}`}>{runTitle(r)}</a>
        <span className="muted small" title={formatTime(at)}>
          {r.title ? `${runLabel(r)} · ` : ""}
          {when}
        </span>
      </span>
      <Status s={shownStatusOf(r)} />
    </li>
  );
}
