// Markdown as React elements (lib/markdown.ts reads it). Never sets inner HTML: model text is
// shown as text. Links are https only and open outside the app (a new window in a browser,
// the default browser from the Mac app).
import type { ReactNode } from "react";
import "../styles/results.css";
import { listTree, parseMarkdown, type Block, type Inline, type ListTree } from "../lib/markdown";

function inlines(c: Inline[], key = ""): ReactNode[] {
  return c.map((x, i) => {
    const k = `${key}${i}`;
    switch (x.t) {
      case "text":
        return x.v;
      case "br":
        return <br key={k} />;
      case "code":
        return <code key={k}>{x.v}</code>;
      case "strong":
        return <strong key={k}>{inlines(x.c, `${k}.`)}</strong>;
      case "em":
        return <em key={k}>{inlines(x.c, `${k}.`)}</em>;
      case "link":
        return (
          <a key={k} href={x.href} target="_blank" rel="noopener noreferrer">
            {inlines(x.c, `${k}.`)}
          </a>
        );
    }
  });
}

function list(t: ListTree, key: number): ReactNode {
  const items = t.items.map((it, j) => (
    <li key={j}>
      {inlines(it.c)}
      {it.lists.map(list)}
    </li>
  ));
  return t.ordered ? (
    <ol key={key} start={t.start !== 1 ? t.start : undefined}>
      {items}
    </ol>
  ) : (
    <ul key={key}>{items}</ul>
  );
}

/** A table that scrolls sideways on its own when the page is too narrow for it. With `stack` (its
 * cells carry a `data-label`), a very narrow one shows each row as a small list instead. */
export function TableBox({ label, stack = false, children }: { label: string; stack?: boolean; children: ReactNode }) {
  return (
    <div className={`table-box ${stack ? "stack" : ""}`} role="region" aria-label={label} tabIndex={0}>
      <table>{children}</table>
    </div>
  );
}

function block(b: Block, i: number): ReactNode {
  switch (b.t) {
    case "p":
      return <p key={i}>{inlines(b.c)}</p>;
    case "h": {
      const Tag = (b.level <= 2 ? "h4" : "h5") as "h4" | "h5";
      return <Tag key={i}>{inlines(b.c)}</Tag>;
    }
    case "code":
      return (
        <pre key={i} className="md-code" data-lang={b.lang || undefined}>
          <code>{b.v}</code>
        </pre>
      );
    case "quote":
      return <blockquote key={i}>{inlines(b.c)}</blockquote>;
    case "hr":
      return <hr key={i} />;
    case "list":
      return list(listTree(b), i);
    case "table": {
      const align = (n: number) => (b.align[n] ? `align-${b.align[n]}` : undefined);
      return (
        <TableBox key={i} label="Table">
          <thead>
            <tr>
              {b.head.map((c, n) => (
                <th key={n} scope="col" className={align(n)}>
                  {inlines(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {b.rows.map((r, m) => (
              <tr key={m}>
                {r.map((c, n) => (
                  <td key={n} className={align(n)}>
                    {inlines(c)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </TableBox>
      );
    }
  }
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  return <div className={`md${className ? ` ${className}` : ""}`}>{parseMarkdown(text).map(block)}</div>;
}
