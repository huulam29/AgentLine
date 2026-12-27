// Files dropped on a text field of Start a run (api/files.py reads them): the text goes into the
// box, so people see and can edit exactly what the AI gets. Pure functions; FileText.tsx is the UI.

import { PICTURE_TYPES } from "./picture";
import { listWords } from "./words";

/** POST /api/files/text */
export interface FileText {
  name: string;
  text: string;
  words: number;
  /** what was left out, in sentences */
  notes: string[];
  /** a picture: the model that read it */
  by?: string;
  /** only its start is here (a Chat message has room for so much) */
  cut?: boolean;
}

export const FILE_LIMIT = 10 * 1024 * 1024;

/** What the file picker offers; the server decides, so a dropped file of another kind still gets
 * a sentence that says what to do. */
export const FILE_TYPES = `.txt,.md,.csv,.tsv,.json,.html,.htm,.docx,.xlsx,.pptx,.pdf,.rtf,.odt,.ods,.odp,.eml,${PICTURE_TYPES}`;

export const wordsText = (n: number): string => `${n.toLocaleString("en-US")} ${n === 1 ? "word" : "words"}`;

const heading = (name: string) => `## ${name}`;

/** The box's text with a file's text added. One file into an empty box goes in as it is. As soon
 * as there is more than one text, each file gets its name as a heading, also the first one when
 * its text still starts the box (`first`: the only file added so far). */
export function addFileText(box: string, file: FileText, first?: FileText | null): string {
  const before = box.trimEnd();
  if (!before.trim()) return file.text;
  const named = first && before.startsWith(first.text) ? `${heading(first.name)}\n\n${before}` : before;
  return `${named}\n\n${heading(file.name)}\n\n${file.text}`;
}

/** Characters of files one Chat message takes; the server cuts a message at 60,000. */
export const CHAT_FILE_ROOM = 50_000;

/** A file for a Chat message, next to the ones already there: cut with a note when it doesn't fit,
 * null when there is no room at all. */
export function forChat(file: FileText, others: FileText[]): FileText | null {
  const room = CHAT_FILE_ROOM - others.reduce((n, f) => n + f.text.length, 0);
  if (file.text.length <= room) return file;
  if (room < 1000) return null;
  const cut = file.text.slice(0, room);
  const text = cut.slice(0, Math.max(cut.lastIndexOf(" "), room / 2));
  const words = text.split(/\s+/).filter(Boolean).length;
  return { ...file, cut: true, text: `${text}\n[The rest of this file didn't fit.]`, words, notes: [...file.notes, `Long: only the first ${wordsText(words)} go along.`] };
}

/** What the Chat's model gets: the words, then each file between marks. */
export function withFiles(content: string, files: Pick<FileText, "name" | "text">[] = []): string {
  const name = (n: string) => n.replace(/["\n\]]/g, " ");
  return [content, ...files.map((f) => `[File "${name(f.name)}"]\n${f.text}\n[End of "${name(f.name)}"]`)].join("\n\n");
}

/** Several files as one text, like dropping them on an empty box one after another. */
export function joinedText(files: Pick<FileText, "name" | "text">[]): string {
  const all = files.map((f) => ({ words: 0, notes: [], ...f }));
  return all.reduce((box, f, i) => addFileText(box, f, i === 1 ? all[0] : null), "");
}

/** Why the browser shouldn't even send a file, or null. */
export function tooBig(file: { name: string; size: number }): string | null {
  return file.size > FILE_LIMIT ? `${file.name}: this file is too big, the limit is 10 MB. Copy the part you need and paste it in the box.` : null;
}

/** "Added notes.docx and plan.xlsx" for screen readers. */
export function addedText(files: FileText[]): string {
  return files.length ? `Added ${listWords(files.map((f) => f.name))}` : "";
}
