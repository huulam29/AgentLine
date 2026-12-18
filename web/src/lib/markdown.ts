// A small Markdown reader for Chat replies and run results (phase 56). It turns text into a
// tree that components/Markdown.tsx renders as React elements, so no HTML from a model ever
// reaches the page. Covers paragraphs, headings, bold, italic, inline code, code blocks,
// bullet and numbered lists, quotes, rules and links (https only).

export type Inline =
  | { t: "text"; v: string }
  | { t: "br" }
  | { t: "code"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "link"; href: string; c: Inline[] };

export interface ListItem {
  c: Inline[];
  depth: number;
}

export type Block =
  | { t: "p"; c: Inline[] }
  | { t: "h"; level: number; c: Inline[] }
  | { t: "code"; lang: string; v: string }
  | { t: "list"; ordered: boolean; start: number; items: ListItem[] }
  | { t: "quote"; c: Inline[] }
  | { t: "hr" };

/** Only https links become links; anything else (javascript:, http:, file:) stays text. */
export function safeHref(href: string): string | null {
  try {
    const u = new URL(href);
    return u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

const CODE = /`([^`\n]+)`/y;
const STRONG = [/\*\*(?=\S)([\s\S]*?\S)\*\*/y, /__(?=\S)([\s\S]*?\S)__(?!\w)/y];
const EM = [/\*(?=[^\s*])([^*]*?[^\s*])\*/y, /_(?=[^\s_])([^_]*?[^\s_])_(?!\w)/y];
const LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)/y;
const AUTO = /https:\/\/[^\s<>()]*[^\s<>().,;:!?'"*_]/y;

function at(re: RegExp, s: string, i: number): RegExpExecArray | null {
  re.lastIndex = i;
  return re.exec(s);
}

export function parseInline(s: string): Inline[] {
  const out: Inline[] = [];
  let text = "";
  const flush = () => {
    if (text) out.push({ t: "text", v: text });
    text = "";
  };
  let i = 0;
  while (i < s.length) {
    const ch = s[i];
    const prevWord = i > 0 && /\w/.test(s[i - 1]);
    let m: RegExpExecArray | null = null;
    if (ch === "\n") {
      flush();
      out.push({ t: "br" });
      i += 1;
      continue;
    }
    if (ch === "\\" && i + 1 < s.length && /[\\`*_[\]()#>-]/.test(s[i + 1])) {
      text += s[i + 1];
      i += 2;
      continue;
    }
    if (ch === "`" && (m = at(CODE, s, i))) {
      flush();
      out.push({ t: "code", v: m[1] });
    } else if ((ch === "*" || (ch === "_" && !prevWord)) && (m = at(STRONG[ch === "*" ? 0 : 1], s, i))) {
      flush();
      out.push({ t: "strong", c: parseInline(m[1]) });
    } else if ((ch === "*" || (ch === "_" && !prevWord)) && (m = at(EM[ch === "*" ? 0 : 1], s, i))) {
      flush();
      out.push({ t: "em", c: parseInline(m[1]) });
    } else if (ch === "[" && (m = at(LINK, s, i))) {
      flush();
      const href = safeHref(m[2]);
      if (href) out.push({ t: "link", href, c: parseInline(m[1]) });
      else out.push(...parseInline(m[1]));
    } else if (ch === "h" && !prevWord && (m = at(AUTO, s, i))) {
      flush();
      const href = safeHref(m[0]);
      out.push(href ? { t: "link", href, c: [{ t: "text", v: m[0] }] } : { t: "text", v: m[0] });
    }
    if (m) {
      i += m[0].length;
    } else {
      text += ch;
      i += 1;
    }
  }
  flush();
  return out;
}

const FENCE = /^\s*(```|~~~)\s*([\w+-]*)\s*$/;
const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const QUOTE = /^\s*>\s?(.*)$/;

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let para: string[] = [];
  const endPara = () => {
    if (para.length) blocks.push({ t: "p", c: parseInline(para.join("\n")) });
    para = [];
  };
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const fence = FENCE.exec(line);
    if (fence) {
      endPara();
      const body: string[] = [];
      i += 1;
      while (i < lines.length && !(FENCE.exec(lines[i])?.[1] === fence[1])) body.push(lines[i++]);
      blocks.push({ t: "code", lang: fence[2], v: body.join("\n") });
      i += 1; // the closing fence (or the end)
      continue;
    }
    if (!line.trim()) {
      endPara();
      i += 1;
      continue;
    }
    const h = HEADING.exec(line);
    if (h) {
      endPara();
      blocks.push({ t: "h", level: h[1].length, c: parseInline(h[2]) });
      i += 1;
      continue;
    }
    if (RULE.test(line)) {
      endPara();
      blocks.push({ t: "hr" });
      i += 1;
      continue;
    }
    if (QUOTE.test(line)) {
      endPara();
      const q: string[] = [];
      while (i < lines.length && QUOTE.test(lines[i])) q.push(QUOTE.exec(lines[i++])![1]);
      blocks.push({ t: "quote", c: parseInline(q.join("\n")) });
      continue;
    }
    const item = ITEM.exec(line);
    if (item) {
      endPara();
      const ordered = /\d/.test(item[2]);
      const list: Block & { t: "list" } = { t: "list", ordered, start: ordered ? parseInt(item[2], 10) : 1, items: [] };
      const base = item[1].length;
      let cur: string[] | null = null;
      let depth = 0;
      const push = () => {
        if (cur) list.items.push({ c: parseInline(cur.join("\n")), depth });
      };
      while (i < lines.length) {
        const l = lines[i];
        const m = ITEM.exec(l);
        if (m && (/\d/.test(m[2]) === ordered || m[1].length > base)) {
          push();
          depth = Math.min(3, Math.max(0, Math.floor((m[1].length - base) / 2)));
          cur = [m[3]];
        } else if (m && m[1].length <= base) {
          break; // the other kind of list starts
        } else if (l.trim() && /^\s{2,}/.test(l) && cur) {
          cur.push(l.trim()); // continuation of the item
        } else {
          break;
        }
        i += 1;
      }
      push();
      blocks.push(list);
      continue;
    }
    para.push(line);
    i += 1;
  }
  endPara();
  return blocks;
}

/** Inline content back to plain text (link targets kept in brackets). */
export function inlineText(c: Inline[]): string {
  return c
    .map((x) =>
      x.t === "text" || x.t === "code"
        ? x.v
        : x.t === "br"
          ? "\n"
          : x.t === "link"
            ? `${inlineText(x.c)}${inlineText(x.c) === x.href ? "" : ` (${x.href})`}`
            : inlineText(x.c),
    )
    .join("");
}

/** Does this text use Markdown worth rendering (or saving as .md)? */
export function looksLikeMarkdown(s: string): boolean {
  return /(^|\n)\s*(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```)|\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\(https?:/.test(s);
}
