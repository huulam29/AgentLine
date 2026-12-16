// Markdown as React elements (lib/markdown.ts reads it). Never sets inner HTML: model text is
// shown as text. Links are https only and open outside the app (a new window in a browser,
// the default browser from the Mac app).
import type { ReactNode } from "react";
import { parseMarkdown, type Block, type Inline } from "../lib/markdown";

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
    case "list": {
      const items = b.items.map((it, j) => (
        <li key={j} className={it.depth ? `md-depth-${it.depth}` : undefined}>
          {inlines(it.c)}
        </li>
      ));
      return b.ordered ? (
        <ol key={i} start={b.start !== 1 ? b.start : undefined}>
          {items}
        </ol>
      ) : (
        <ul key={i}>{items}</ul>
      );
    }
  }
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  return <div className={`md${className ? ` ${className}` : ""}`}>{parseMarkdown(text).map(block)}</div>;
}
