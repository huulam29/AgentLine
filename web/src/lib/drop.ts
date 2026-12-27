// Files from a drop, a dropped folder opened into its files. The browser hands a folder over as one
// item that can't be read; its entries are only there while the drop event runs, so call this in
// the handler itself.

/** More than this is a folder dropped by mistake (a whole disk, a code project). */
export const MAX_DROPPED = 1000;

type Entry = Pick<FileSystemEntry, "isFile" | "isDirectory" | "name">;
type FileEntry = Entry & { file(ok: (f: File) => void, no: (e: unknown) => void): void };
type FolderEntry = Entry & { createReader(): { readEntries(ok: (e: Entry[]) => void, no: (e: unknown) => void): void } };

const hidden = (name: string) => /^(\.|~\$|Thumbs\.db$|desktop\.ini$)/i.test(name);
const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name, undefined, { numeric: true });

async function inFolder(folder: FolderEntry, into: File[]): Promise<void> {
  const reader = folder.createReader();
  const all: Entry[] = [];
  for (;;) {
    // a folder comes in parts, until an empty one
    const some = await new Promise<Entry[]>((ok, no) => reader.readEntries(ok, no));
    if (!some.length) break;
    all.push(...some);
    if (all.length > MAX_DROPPED) break;
  }
  for (const e of all.sort(byName)) {
    if (into.length >= MAX_DROPPED) return;
    if (hidden(e.name)) continue;
    if (e.isDirectory) await inFolder(e as FolderEntry, into);
    else into.push(await new Promise<File>((ok, no) => (e as FileEntry).file(ok, no)));
  }
}

/** The dropped files; those of a folder in the order of their names, without hidden ones. */
export async function droppedFiles(d: Pick<DataTransfer, "files" | "items">): Promise<File[]> {
  const files = [...d.files];
  const entries = [...d.items].filter((i) => i.kind === "file").map((i) => i.webkitGetAsEntry?.() as Entry | null | undefined);
  if (!entries.some((e) => e?.isDirectory)) return files;
  const out: File[] = [];
  for (const [i, e] of entries.entries()) {
    if (e?.isDirectory) await inFolder(e as FolderEntry, out);
    else if (files[i]) out.push(files[i]);
  }
  return out;
}
