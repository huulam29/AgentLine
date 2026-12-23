// The Pipelines home (phase 66): a card per pipeline with its last run and a Run button, and the
// template gallery ("New pipeline", or inline when there are no pipelines yet).
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { pipelineTitle } from "../lib/approvals";
import { formatTime, shownStatusOf } from "../lib/runs";
import {
  nameProblem,
  slugName,
  suggestName,
  takenNames,
  templateCards,
  templateGroups,
  type TemplateCard,
} from "../lib/templates";
import { runTitle } from "../lib/runList";
import { onRunsChanged } from "../lib/live";
import type { PipelineSummary, RunRow } from "../types";
import { Icon, Status } from "./Icon";
import { ImportButton } from "./ImportExport";
import { ScheduleLine, useSchedules } from "./ScheduleLine";
import "../styles/runs.css";
import { rememberStartPipeline, tryWithExample } from "./StartRun";
import "../styles/gallery.css";

const go = (path: string) => {
  window.location.hash = path;
};

/** Opens the Start run dialog (it lives in the run list: #/runs/new), with `pipeline` chosen. */
export const startRun = (pipeline?: string) => {
  if (pipeline) rememberStartPipeline(pipeline);
  go("/runs/new");
};

const errText = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : String(e));

export function PipelinesHome({
  pipelines,
  loaded,
  onChanged,
}: {
  pipelines: PipelineSummary[];
  /** the list was fetched at least once (so "none" means none) */
  loaded: boolean;
  onChanged: () => void;
}) {
  const [gallery, setGallery] = useState(() => /[?&]new\b/.test(window.location.hash));
  const [descriptions, setDescriptions] = useState<Record<string, string>>({});
  const [runs, setRuns] = useState<RunRow[]>([]);
  // #/pipelines?new (the command palette's New Pipeline…) opens the gallery
  useEffect(() => {
    const on = () => {
      if (/^#\/pipelines\?new\b/.test(window.location.hash)) {
        setGallery(true);
        window.location.replace("#/pipelines");
      }
    };
    on();
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    let live = true;
    for (const p of pipelines) {
      if (descriptions[p.name] !== undefined) continue;
      api
        .pipeline(p.name)
        .then((r) => live && setDescriptions((d) => ({ ...d, [p.name]: r.model.description ?? "" })))
        .catch(() => {});
    }
    return () => {
      live = false;
    };
  }, [pipelines]);
  useEffect(() => {
    let live = true;
    const load = () =>
      api
        .latestRuns()
        .then((r) => live && setRuns(r.runs))
        .catch(() => {});
    void load();
    const t = setInterval(() => {
      if (!document.hidden) void load();
    }, 5000);
    const off = onRunsChanged(() => void load());
    return () => {
      live = false;
      clearInterval(t);
      off();
    };
  }, []);
  const last = new Map(runs.map((r) => [r.flow, r]));
  const schedules = useSchedules();
  const created = (name: string, example?: boolean) => {
    setGallery(false);
    onChanged();
    if (example) tryWithExample(name);
    else go(`/pipelines/${name}`);
  };

  if (loaded && !pipelines.length)
    return (
      <div className="page">
        <div className="page-body home">
          <div className="home-intro">
            <h1>Make your first pipeline</h1>
            <p className="muted">
              A pipeline is a set of steps an AI follows for you, with you approving where it matters. Pick one to
              start from; you can change everything later.
            </p>
          </div>
          <TemplateGallery taken={[]} onCreated={created} />
        </div>
      </div>
    );

  return (
    <div className="page">
      <div className="toolbar">
        <strong>Pipelines</strong>
        <span className="spacer" />
        <ImportButton onImported={created} />
        <button type="button" className="primary" onClick={() => setGallery(true)}>
          <Icon name="plus" />
          New pipeline
        </button>
      </div>
      <div className="page-body home">
        {!loaded && <p className="muted">Loading…</p>}
        <div className="home-grid">
          {pipelines.map((p) => {
            const flow = p.pipeline ?? p.name;
            const r = last.get(flow);
            const desc = descriptions[p.name];
            return (
              <section key={p.name} className="card home-card">
                <a className="home-card-title" href={`#/pipelines/${p.name}`} title={flow}>
                  {pipelineTitle(flow)}
                </a>
                <p className="muted home-card-desc">{desc === undefined ? " " : desc || "No description yet."}</p>
                <ScheduleLine name={p.name} loaded={schedules.loaded} row={schedules.rows.find((s) => s.name === p.name)} />
                <div className="home-card-foot">
                  {r ? (
                    <a className="home-last-run small" href={`#/runs/${r.id}`} title={`${runTitle(r)}, ${formatTime(r.created_at)}`}>
                      <span className="muted">Last run:</span> <Status s={shownStatusOf(r)} />
                      <span className="home-last-title muted">
                        {r.title || `#${r.number}`}
                      </span>
                    </a>
                  ) : (
                    <span className="small muted">Not run yet</span>
                  )}
                  {p.issues > 0 && (
                    <span className="badge badge-issue" title="Open it to see what to fix">
                      {p.issues} to fix
                    </span>
                  )}
                  <span className="spacer" />
                  <a className="button-link" href={`#/pipelines/${p.name}`}>
                    Open
                  </a>
                  <button type="button" className="primary" onClick={() => startRun(p.name)} title={`Start a run of ${pipelineTitle(flow)}`}>
                    Run
                  </button>
                </div>
              </section>
            );
          })}
        </div>
      </div>
      {gallery && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="gallery-title">
          <div className="modal wide">
            <h2 id="gallery-title">New pipeline</h2>
            <p className="muted">Pick what you want help with. You can change everything later.</p>
            <TemplateGallery taken={takenNames(pipelines)} onCreated={created} onCancel={() => setGallery(false)} />
          </div>
        </div>
      )}
    </div>
  );
}

/** A card per packaged template, everyday ones first, with a search. "Use this" asks only for a
 * name; "Try it with an example" makes the pipeline and opens Start a run with a sample in it. */
export function TemplateGallery({
  taken,
  onCreated,
  onCancel,
}: {
  taken: string[];
  /** `example`: open Start a run with the template's sample instead of the pipeline */
  onCreated: (name: string, example?: boolean) => void;
  onCancel?: () => void;
}) {
  const [cards, setCards] = useState<TemplateCard[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<TemplateCard | null>(null);
  const [query, setQuery] = useState("");
  const [trying, setTrying] = useState<string | null>(null);
  const tryIt = async (c: TemplateCard) => {
    setTrying(c.name);
    setError(null);
    const name = suggestName(c.name, taken);
    try {
      await api.createFromTemplate(c.name, name);
      onCreated(name, true);
    } catch (e) {
      setError(errText(e));
      setTrying(null);
    }
  };
  useEffect(() => {
    api
      .templates()
      .then((t) => setCards(templateCards(t)))
      .catch((e) => setError(errText(e)));
  }, []);
  useEffect(() => {
    if (!onCancel) return;
    const on = (e: KeyboardEvent) => e.key === "Escape" && !chosen && onCancel();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [onCancel, chosen]);
  if (chosen)
    return (
      <NameForm
        card={chosen}
        taken={taken}
        onBack={() => setChosen(null)}
        onCreated={onCreated}
      />
    );
  const groups = templateGroups(cards ?? [], query);
  return (
    <>
      <label className="gallery-search">
        <span className="sr-only">Search templates</span>
        <Icon name="search" />
        <input type="search" value={query} placeholder="Search: meeting, reply, feedback…" onChange={(e) => setQuery(e.target.value)} />
      </label>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
      {!cards && !error && <p className="muted">Loading templates…</p>}
      {cards && !groups.length && (
        <p className="muted" role="status">
          No template matches "{query.trim()}". Try another word, or describe what you need in the Chat.
        </p>
      )}
      {groups.map((g) => (
        <section key={g.id} className="gallery-group" aria-labelledby={`gallery-${g.id}`}>
          <h3 id={`gallery-${g.id}`}>{g.title}</h3>
          <p className="muted small">{g.help}</p>
          <div className="template-grid" role="list" aria-labelledby={`gallery-${g.id}`}>
            {g.cards.map((c) => (
              <div key={c.name} role="listitem" className={`template-card ${c.starter ? "starter" : ""}`}>
                <span className="template-head">
                  <strong>{c.title}</strong>
                  {c.starter && <span className="badge badge-start">Start here</span>}
                </span>
                <span className="template-desc">{c.description}</span>
                {(c.give || c.get) && (
                  <dl className="template-io">
                    <div>
                      <dt>You give</dt>
                      <dd>{c.give}</dd>
                    </div>
                    <div>
                      <dt>You get</dt>
                      <dd>{c.get}</dd>
                    </div>
                  </dl>
                )}
                <span className={`template-needs small ${c.simple ? "ok" : ""}`}>
                  <Icon name={c.simple ? "check" : "alert"} />
                  {c.needsLine}
                </span>
                <span className="template-actions">
                  <button type="button" aria-label={`Use this: ${c.title}`} disabled={trying !== null} onClick={() => setChosen(c)}>
                    Use this
                  </button>
                  {c.example && (
                    <button
                      type="button"
                      className="link"
                      aria-label={`Try ${c.title} with an example`}
                      disabled={trying !== null}
                      onClick={() => void tryIt(c)}
                    >
                      {trying === c.name ? "Getting it ready…" : "Try it with an example"}
                    </button>
                  )}
                </span>
              </div>
            ))}
          </div>
        </section>
      ))}
      {onCancel && (
        <div className="modal-foot">
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      )}
    </>
  );
}

function NameForm({
  card,
  taken,
  onBack,
  onCreated,
}: {
  card: TemplateCard;
  taken: string[];
  onBack: () => void;
  onCreated: (name: string) => void;
}) {
  const [name, setName] = useState(() => suggestName(card.name, taken));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.select();
  }, []);
  // spaces and other characters are fine to type: the pipeline gets the name as a slug
  const slug = slugName(name);
  const problem = name.trim() ? nameProblem(slug, taken) : nameProblem("", taken);
  const shown = error ?? (name.trim() && problem ? problem : null);
  return (
    <form
      className="template-name"
      onSubmit={async (e) => {
        e.preventDefault();
        if (problem) return setError(problem);
        setBusy(true);
        setError(null);
        try {
          const r = await api.createFromTemplate(card.name, slug);
          onCreated(r.name);
        } catch (err) {
          setError(errText(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <p>
        <strong>{card.title}</strong> <span className="muted">· {card.needsLine}</span>
      </p>
      <p className="muted">{card.description}</p>
      <label className="field">
        <span className="field-name" id="pipeline-name-label">
          Name your pipeline
        </span>
        <input
          ref={input}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setError(null);
          }}
          aria-labelledby="pipeline-name-label"
          aria-describedby="pipeline-name-help"
          aria-invalid={shown ? true : undefined}
        />
        <span className="help" id="pipeline-name-help">
          {shown ? (
            <span className="issue" role="alert">
              {shown}
            </span>
          ) : slug && slug !== name.trim() ? (
            <>
              It will be saved as <code>{slug}</code>.
            </>
          ) : (
            "Use letters, numbers and dashes, like my-summaries. Spaces become dashes."
          )}
        </span>
      </label>
      <div className="modal-foot">
        <button type="button" onClick={onBack} disabled={busy}>
          Back
        </button>
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
    </form>
  );
}
