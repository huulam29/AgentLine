// Help (spec 016): the user guide, searchable, with a part for each page of the app.
import { useEffect, useMemo, useRef, useState } from "react";
import { parseGuide, searchGuide, type HelpSection } from "../lib/help";
import { Icon } from "./Icon";
import { Markdown } from "./Markdown";
import "../styles/help.css";

export function Help({ section, onShortcuts }: { section?: string; onShortcuts: () => void }) {
  const [guide, setGuide] = useState<HelpSection[] | null>(null);
  const [error, setError] = useState(false);
  const [query, setQuery] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const body = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // its own file, fetched when Help first opens
    import("../../../docs/user-guide.md?raw").then(
      (m) => setGuide(parseGuide(m.default)),
      () => setError(true),
    );
  }, []);
  const hits = useMemo(() => searchGuide(guide ?? [], query), [guide, query]);
  const current = guide?.find((s) => s.id === section) ?? guide?.[0];
  const moved = useRef(false);
  useEffect(() => {
    body.current?.scrollTo?.({ top: 0 });
    if (moved.current) heading.current?.focus({ preventScroll: true });
  }, [current?.id]);
  const open = (id: string) => {
    moved.current = true;
    setQuery("");
    window.location.hash = `/help/${id}`;
  };
  if (error) return <p className="issue pad">Help couldn't be loaded. Reload the page to try again.</p>;
  if (!guide || !current) return <p className="muted pad">Loading…</p>;
  const next = guide[guide.indexOf(current) + 1];
  return (
    <div className="page">
      <div className="toolbar">
        <strong>Help</strong>
        <span className="spacer" />
        <button type="button" onClick={onShortcuts}>
          Keyboard shortcuts
        </button>
      </div>
      <div className="help-layout">
        <nav className="help-nav" aria-label="Help topics">
          <label className="help-search">
            <Icon name="search" />
            <input
              type="search"
              value={query}
              placeholder="Search help"
              aria-label="Search help"
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && hits[0]) open(hits[0].section.id);
                if (e.key === "Escape") setQuery("");
              }}
            />
          </label>
          <select
            className="help-pick"
            aria-label="Help topic"
            value={current.id}
            onChange={(e) => open(e.target.value)}
          >
            {guide.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <ul>
            {guide.map((s) => (
              <li key={s.id}>
                <a
                  href={`#/help/${s.id}`}
                  className={s.id === current.id && !query ? "on" : ""}
                  aria-current={s.id === current.id ? "page" : undefined}
                  onClick={() => {
                    moved.current = true;
                    setQuery("");
                  }}
                >
                  {s.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="help-body" ref={body}>
          {query.trim() ? (
            <section aria-live="polite">
              <h1>{hits.length ? `${hits.length} ${hits.length === 1 ? "topic" : "topics"} found` : "Nothing found"}</h1>
              {!hits.length && (
                <p className="muted">Try fewer or other words, or ask the Chat: it knows your pipelines and settings.</p>
              )}
              <ul className="help-hits">
                {hits.map((h) => (
                  <li key={h.section.id}>
                    <button type="button" className="link" onClick={() => open(h.section.id)}>
                      {h.section.title}
                    </button>
                    <p className="muted small">{h.snippet}</p>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <article>
              <h1 ref={heading} tabIndex={-1}>
                {current.title}
              </h1>
              <Markdown text={current.body} />
              {next && (
                <p className="help-next">
                  Next:{" "}
                  <button type="button" className="link" onClick={() => open(next.id)}>
                    {next.title}
                  </button>
                </p>
              )}
            </article>
          )}
        </div>
      </div>
    </div>
  );
}
