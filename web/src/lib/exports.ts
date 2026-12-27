// A result as something to take along: plain text (Copy, .txt), blocks for a Word file
// (docxwrite.py) and the choices of the Save menu. Pure functions over Markdown text.

import { inlineText, listTree, parseMarkdown, type Inline, type ListTree } from "./markdown";
import { tablesIn, type NamedTable } from "./table";

export interface Run {
  text: string;
  bold?: boolean;
  italic?: boolean;
  code?: boolean;
}

export type DocxBlock =
  | { t: "h"; level: number; runs: Run[] }
  | { t: "p"; runs: Run[]; quote?: boolean }
  | { t: "li"; ordered: boolean; depth: number; list: number; start: number; runs: Run[] }
  | { t: "table"; rows: Run[][][] }
  | { t: "code"; text: string }
  | { t: "page" };

function runs(c: Inline[], style: Omit<Run, "text"> = {}): Run[] {
  return c.flatMap((x): Run[] => {
    switch (x.t) {
      case "text":
        return [{ text: x.v, ...style }];
      case "br":
        return [{ text: "\n", ...style }];
      case "code":
        return [{ text: x.v, ...style, code: true }];
      case "strong":
        return runs(x.c, { ...style, bold: true });
      case "em":
        return runs(x.c, { ...style, italic: true });
      case "link":
        return [{ text: inlineText([x]), ...style }];
    }
  });
}

export function docxBlocks(md: string): DocxBlock[] {
  const out: DocxBlock[] = [];
  let count = 0; // one number per list, so each numbered list starts on its own
  const list = (t: ListTree, depth: number) => {
    const id = ++count;
    for (const it of t.items) {
      out.push({ t: "li", ordered: t.ordered, depth, list: id, start: t.start, runs: runs(it.c) });
      it.lists.forEach((l) => list(l, depth + 1));
    }
  };
  for (const b of parseMarkdown(md)) {
    if (b.t === "h") out.push({ t: "h", level: Math.min(3, b.level), runs: runs(b.c) });
    else if (b.t === "p") out.push({ t: "p", runs: runs(b.c) });
    else if (b.t === "quote") out.push({ t: "p", runs: runs(b.c), quote: true });
    else if (b.t === "code") out.push({ t: "code", text: b.v });
    else if (b.t === "table") out.push({ t: "table", rows: [b.head, ...b.rows].map((r) => r.map((c) => runs(c))) });
    else if (b.t === "list") list(listTree(b), 0);
  }
  return out;
}

/** Several results as one document: each under its name, on a page of its own. */
export function onePageEach(docs: { name: string; text: string }[]): DocxBlock[] {
  return docs.flatMap((d, i): DocxBlock[] => [...(i ? [{ t: "page" as const }] : []), { t: "h", level: 1, runs: [{ text: d.name }] }, ...docxBlocks(d.text)]);
}

/** Markdown without its marks, for pasting into an email or a letter. */
export function plainText(md: string): string {
  const list = (t: ListTree, pad: string): string =>
    t.items
      .map((it, i) => {
        const mark = t.ordered ? `${t.start + i}. ` : "- ";
        const body = inlineText(it.c).replace(/\n/g, `\n${pad}${" ".repeat(mark.length)}`);
        return [`${pad}${mark}${body}`, ...it.lists.map((l) => list(l, `${pad}  `))].join("\n");
      })
      .join("\n");
  let out = "";
  let last = "";
  for (const b of parseMarkdown(md)) {
    const text =
      b.t === "list"
        ? list(listTree(b), "")
        : b.t === "table"
          ? [b.head, ...b.rows].map((r) => r.map((c) => inlineText(c).replace(/\n/g, "; ")).join(" | ")).join("\n")
          : b.t === "code"
            ? b.v
            : b.t === "hr"
              ? "---"
              : inlineText(b.c);
    out += `${out ? (last === "h" ? "\n" : "\n\n") : ""}${text}`;
    last = b.t;
  }
  return out;
}

export type SaveChoice =
  | { kind: "docx"; label: string; filename: string }
  | { kind: "xlsx"; label: string; filename: string; tables: NamedTable[] }
  | { kind: "text"; label: string; filename: string; type: string; text: string };

export const safeName = (s: string, or: string) =>
  s
    .replace(/[^\p{L}\p{N}_.-]+/gu, "-")
    .replace(/^[-.]+|[-.]+$/g, "")
    .slice(0, 80) || or;

/** What Save offers for a result: Word first, an Excel file when it has tables, then the plain kinds. */
export function saveChoices(name: string, md: string, values: unknown[]): SaveChoice[] {
  const base = safeName(name, "result");
  const tables: NamedTable[] = values.flatMap((v) => tablesIn(v));
  return [
    { kind: "docx", label: "Word document", filename: `${base}.docx` },
    ...(tables.length
      ? [{ kind: "xlsx" as const, label: tables.length > 1 ? `Excel file, ${tables.length} tables` : "Excel file", filename: `${base}.xlsx`, tables }]
      : []),
    { kind: "text", label: "Plain text", filename: `${base}.txt`, type: "text/plain", text: plainText(md) },
    { kind: "text", label: "Markdown", filename: `${base}.md`, type: "text/markdown", text: md },
  ];
}

const MAX_MAILTO = 1900; // Windows cuts longer ones

/** A new email in the person's own mail app. `copy`: the text is too long for that, so the email says to paste it. */
export function newEmail(subject: string, md: string): { href: string; copy: string | null } {
  const text = plainText(md);
  const link = (body: string) => `mailto:?subject=${encodeURIComponent(subject.replace(/\s+/g, " ").trim())}&body=${encodeURIComponent(body.replace(/\r?\n/g, "\r\n"))}`;
  const href = link(text);
  return href.length <= MAX_MAILTO ? { href, copy: null } : { href: link("(Paste the text here: it is on your clipboard.)"), copy: text };
}
