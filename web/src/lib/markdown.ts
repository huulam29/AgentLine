// A small Markdown reader for Chat replies and run results (phase 56). It turns text into a
// tree that components/Markdown.tsx renders as React elements, so no HTML from a model ever
// reaches the page. Covers paragraphs, headings, bold, italic, inline code, code blocks,
// bullet and numbered lists (nested), tables, quotes, rules and links (https only).

export type Inline =
  | { t: "text"; v: string }
  | { t: "br" }
  | { t: "code"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "link"; href: string; c: Inline[] };

export interface ListItem {
  c: Inline[];
  /** 0 for the outer list; `listTree` turns the levels into lists inside items */
  depth: number;
  ordered: boolean;
}

export type Align = "center" | "right" | null;

export type Block =
  | { t: "p"; c: Inline[] }
  | { t: "h"; level: number; c: Inline[] }
  | { t: "code"; lang: string; v: string }
  | { t: "list"; ordered: boolean; start: number; items: ListItem[] }
  | { t: "table"; align: Align[]; head: Inline[][]; rows: Inline[][][] }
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

// The lengths are bounded: an unclosed mark in a long text would otherwise be looked for to the end
// of the text, once per mark.
const CODE = /`([^`\n]+)`/y;
const STRONG = [/\*\*(?=\S)([\s\S]{0,2000}?\S)\*\*/y, /__(?=\S)([\s\S]{0,2000}?\S)__(?!\w)/y];
const EM = [/\*(?=[^\s*])([^*]*?[^\s*])\*/y, /_(?=[^\s_])([^_]*?[^\s_])_(?!\w)/y];
const LINK = /\[([^\]\n]{1,1000})\]\(([^)\s]{1,4000})\)/y;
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
const HEADING = /^(#{1,6})\s+(.*)$/;
const headingText = (s: string) => s.trimEnd().replace(/(^|\s)#+$/, "").trim();
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const QUOTE = /^\s*>\s?(.*)$/;

const width = (indent: string) => indent.replace(/\t/g, "    ").length;

/** A list from line `from`: every item with its level and its own kind (bullet or number), so
 * bullets under a numbered step stay bullets and the numbering goes on after them. Ends at the
 * other kind of list on the outer level, or at text that isn't part of an item. */
function readList(lines: string[], from: number): { list: Block & { t: "list" }; next: number } {
  const first = ITEM.exec(lines[from])!;
  const ordered = /\d/.test(first[2]);
  const list: Block & { t: "list" } = { t: "list", ordered, start: ordered ? parseInt(first[2], 10) : 1, items: [] };
  const levels = [width(first[1])]; // the indent each open level started at
  let cur: { text: string[]; depth: number; ordered: boolean } | null = null;
  const push = () => {
    if (cur) list.items.push({ c: parseInline(cur.text.join("\n")), depth: cur.depth, ordered: cur.ordered });
  };
  let i = from;
  while (i < lines.length) {
    let l = lines[i];
    let skipped = 0;
    if (!l.trim()) {
      // blank lines between items (or before an item's indented text) don't end the list
      while (i + skipped < lines.length && !lines[i + skipped].trim()) skipped += 1;
      l = lines[i + skipped] ?? "";
      if (!l.trim() || (!ITEM.test(l) && !/^(\t| {2,})/.test(l))) break;
    }
    if (FENCE.test(l)) break; // a code block: the numbering after it starts from its own number
    const m = RULE.test(l) ? null : ITEM.exec(l);
    if (m) {
      const at = width(m[1]);
      while (levels.length > 1 && at < levels[levels.length - 1]) levels.pop();
      if (at >= levels[levels.length - 1] + 2 && levels.length < 4) levels.push(at);
      const depth = levels.length - 1;
      const num = /\d/.test(m[2]);
      if (depth === 0 && num !== ordered) break;
      push();
      cur = { text: [m[3]], depth, ordered: num };
    } else if (cur && /^(\t| {2,})/.test(l)) {
      cur.text.push(l.trim());
    } else {
      break;
    }
    i += skipped + 1;
  }
  push();
  return { list, next: i };
}

export interface ListNode {
  c: Inline[];
  /** the lists inside this item, in order */
  lists: ListTree[];
}
export interface ListTree {
  ordered: boolean;
  start: number;
  items: ListNode[];
}

/** A list block's flat items as lists inside items, one <ul> or <ol> per level. */
export function listTree(b: Extract<Block, { t: "list" }>): ListTree {
  const root: ListTree = { ordered: b.ordered, start: b.start, items: [] };
  const open: ListTree[] = [root]; // the list being filled at each level
  for (const it of b.items) {
    const depth = Math.min(it.depth, open.length);
    open.length = Math.min(open.length, depth + 1);
    if (depth > 0) {
      const parents = open[depth - 1].items;
      if (!open[depth] || open[depth].ordered !== it.ordered) {
        open[depth] = { ordered: it.ordered, start: 1, items: [] };
        parents[parents.length - 1].lists.push(open[depth]);
      }
    }
    open[depth].items.push({ c: it.c, lists: [] });
  }
  return root;
}

/** One cell of the line under a table's head. */
const MARK = /^:?-+:?$/;

/** A table line's cells. `\\|` is a pipe inside a cell. */
export function splitRow(line: string): string[] {
  const s = line.trim();
  const cells: string[] = [];
  let cur = "";
  for (let i = s.startsWith("|") ? 1 : 0; i < s.length; i++) {
    if (s[i] === "\\" && s[i + 1] === "|") {
      cur += "|";
      i += 1;
    } else if (s[i] === "|") {
      cells.push(cur.trim());
      cur = "";
    } else {
      cur += s[i];
    }
  }
  if (cur.trim() || !s.endsWith("|")) cells.push(cur.trim());
  return cells;
}

function cellInline(cell: string): Inline[] {
  return parseInline(cell.replace(/<br\s*\/?>/gi, "\n"));
}

/** The header of a table when `line` and the divider under it make one. */
function tableHead(line: string, under: string | undefined): { cells: string[]; align: Align[] } | null {
  if (!under?.includes("|")) return null;
  const marks = splitRow(under);
  if (!marks.length || !marks.every((m) => MARK.test(m))) return null;
  const cells = splitRow(line);
  if (cells.length !== marks.length) return null;
  const align = marks.map((m): Align => (/^:-+:$/.test(m) ? "center" : /-:$/.test(m) ? "right" : null));
  return { cells, align };
}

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
      blocks.push({ t: "h", level: h[1].length, c: parseInline(headingText(h[2])) });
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
    if (ITEM.test(line)) {
      endPara();
      const r = readList(lines, i);
      blocks.push(r.list);
      i = r.next;
      continue;
    }
    const head = line.includes("|") ? tableHead(line, lines[i + 1]) : null;
    if (head) {
      endPara();
      i += 2;
      const rows: Inline[][][] = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|") && !FENCE.test(lines[i])) {
        const cells = splitRow(lines[i++]);
        rows.push(head.cells.map((_, n) => cellInline(cells[n] ?? "")));
      }
      blocks.push({ t: "table", align: head.align, head: head.cells.map(cellInline), rows });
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
  return /(^|\n)[ \t]*(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```)|\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\(https?:|\n[ \t]*\|?[ \t]*:?-+:?[ \t]*\|[ \t:|-]*(\n|$)/.test(s);
}
