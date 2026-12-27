// A text box that also takes files (Start a run): drop or choose them, and their text appears in
// the box, to check and edit before the AI gets it. The server reads the file and keeps nothing.
import { useRef, useState, type KeyboardEvent } from "react";
import { ApiError, api } from "../api";
import { droppedFiles } from "../lib/drop";
import { FILE_TYPES, addFileText, addedText, tooBig, wordsText, type FileText } from "../lib/files";
import { isPicture } from "../lib/picture";
import { Icon } from "./Icon";
import "../styles/start.css";

export function LongText({
  id,
  value,
  onChange,
  onKeyDown,
  rows = 8,
  describedBy,
  invalid,
  placeholder,
  onEach,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  onKeyDown?: (e: KeyboardEvent<HTMLTextAreaElement>) => void;
  rows?: number;
  describedBy?: string;
  invalid?: boolean;
  placeholder?: string;
  /** offered once several files are in the box: one run for each */
  onEach?: (files: FileText[]) => void;
}) {
  const [files, setFiles] = useState<FileText[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [reading, setReading] = useState<{ name: string; picture: boolean } | null>(null);
  const [over, setOver] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const latest = useRef(value); // typing goes on while a file is read
  latest.current = value;
  const shown = value.trim() ? files : []; // an emptied box has no files in it any more

  const add = async (picked: File[]) => {
    const wrong: string[] = [];
    const got = [...shown];
    setProblems([]);
    for (const f of picked) {
      const big = tooBig(f);
      if (big) {
        wrong.push(big);
        continue;
      }
      const picture = isPicture(f);
      setReading({ name: f.name, picture });
      try {
        const t = await (picture ? api.pictureText(f) : api.fileText(f));
        const next = addFileText(latest.current, t, got.length === 1 ? got[0] : null);
        latest.current = next;
        onChange(next);
        got.push(t);
      } catch (e) {
        wrong.push(`${f.name}: ${e instanceof ApiError ? e.message : picture && e instanceof Error && !(e instanceof TypeError) ? e.message : "the file couldn't be read. Is the engine running?"}`);
      }
    }
    setReading(null);
    setFiles(got);
    setProblems(wrong);
  };
  const hasFiles = (e: React.DragEvent) => [...e.dataTransfer.types].includes("Files");

  return (
    <div
      className={`file-text ${over ? "over" : ""}`}
      onDragOver={(e) => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={(e) => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        setOver(false);
        droppedFiles(e.dataTransfer)
          .then((f) => (f.length ? add(f) : setProblems(["There are no files in this folder."])))
          .catch(() => setProblems(["This folder can't be read. Choose the files in it instead."]));
      }}
    >
      <textarea
        id={id}
        rows={rows}
        value={value}
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        placeholder={placeholder}
        onPaste={(e) => {
          // a screenshot; text copied from Word or Excel brings a picture of itself along
          const pictures = [...e.clipboardData.files].filter(isPicture);
          if (!pictures.length || e.clipboardData.types.includes("text/plain")) return;
          e.preventDefault();
          void add(pictures);
        }}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="file-text-foot">
        <button type="button" className="link" disabled={reading !== null} onClick={() => picker.current?.click()}>
          <Icon name="paperclip" /> Add a file
        </button>
        <span className="help">{over ? "Drop it here" : "or drop one on the box: Word, Excel, PowerPoint, PDF, text, email, or a photo (your AI provider reads it)"}</span>
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          accept={FILE_TYPES}
          onChange={(e) => {
            const picked = [...(e.target.files ?? [])];
            e.target.value = ""; // the same file can be chosen again
            void add(picked);
          }}
        />
      </div>
      <div role="status" className="file-text-status">
        {reading && <span className="help">{reading.picture ? `The AI is reading ${reading.name}…` : `Reading ${reading.name}…`}</span>}
        {!reading && shown.length > 0 && <span className="sr-only">{addedText(shown)}</span>}
      </div>
      {shown.length > 0 && (
        <ul className="file-list" aria-label="Files in the box">
          {shown.map((f, i) => (
            <li key={i}>
              <Icon name="check" /> <strong>{f.name}</strong> <span className="muted">{wordsText(f.words)}</span>
              {f.by && <span className="file-note">Read by {f.by}: check names and numbers.</span>}
              {f.notes.map((n) => (
                <span key={n} className="file-note">
                  <Icon name="alert" /> {n}
                </span>
              ))}
            </li>
          ))}
        </ul>
      )}
      {onEach && !reading && shown.length > 1 && (
        <p className="help">
          One run gets all {shown.length} files together.{" "}
          <button type="button" className="link" onClick={() => onEach(shown)}>
            Run it once for each file
          </button>
        </p>
      )}
      {problems.map((p) => (
        <p key={p} className="issue" role="alert">
          {p}
        </p>
      ))}
    </div>
  );
}
