// Run a list (#/lists/new, spec 021): rows in, a look at which column answers which question and
// what is wrong with which row, then one run per row. The server reads and checks everything.
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { runsChanged } from "../lib/live";
import { droppedFiles } from "../lib/drop";
import { FILE_TYPES, tooBig, wordsText, type FileText } from "../lib/files";
import { HOWS, MAX_FILES, estimateText, fileRefusal, filesWord, holdsRows, previewRows, rowsOfFiles, rowsWord, startWords, takeFiles, withColumn, type How, type ListCheck, type RowsRead } from "../lib/lists";
import { isPicture } from "../lib/picture";
import { payloadFrom, startForm, valuesFrom, type FormField, type FormValues } from "../lib/startForm";
import { pipelineTitle } from "../lib/titles";
import { Icon } from "./Icon";
import { PreflightIssues, needsSetup } from "./Preflight";
import { StartForm } from "./StartRun";

const TYPING_MS = 400;
const errText = (e: unknown) => (e instanceof ApiError ? e.message : String((e as Error).message ?? e));
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");

/** Files read elsewhere, without those that can't be a row. */
function usable(all: FileText[]): { files: FileText[]; wrong: string[] } {
  const files: FileText[] = [];
  const wrong: string[] = [];
  for (const f of all) {
    const no = fileRefusal(f.name, f.text, files);
    if (no) wrong.push(no);
    else files.push(f);
  }
  return { files: files.slice(0, MAX_FILES), wrong };
}

export function RunAList({ pipeline: wanted }: { pipeline?: string }) {
  const [pipelines, setPipelines] = useState<string[]>([]);
  const [pipeline, setPipeline] = useState(wanted ?? "");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [handed] = useState(() => takeFiles(wanted)); // from Start a run
  const [fit] = useState(() => usable(handed?.files ?? []));
  const [docs, setDocs] = useState<FileText[]>(fit.files); // one run per file
  const [kept, setKept] = useState(handed?.again ?? null); // an earlier list's rows
  const [progress, setProgress] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<string[]>(fit.wrong);
  const adding = useRef(0); // which reading still counts
  const [how, setHow] = useState<How | undefined>();
  const [read, setRead] = useState<RowsRead | null>(null);
  const [header, setHeader] = useState(false);
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState<string | null>(null);
  const [mapping, setMapping] = useState<Record<string, number> | null>(null); // null: as the names say
  const [form, setForm] = useState<{ pipeline: string; fields: FormField[]; base: Record<string, unknown> } | null>(null);
  const [values, setValues] = useState<FormValues>({});
  const [check, setCheck] = useState<ListCheck | null>(null);
  const [title, setTitle] = useState(handed?.again?.title ?? "");
  const [atOnce, setAtOnce] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const key = useRef(newKey()); // the same list for a click that is sent twice

  useEffect(() => {
    api
      .status()
      .then((s) => {
        setPipelines(s.pipelines);
        setPipeline((p) => (s.pipelines.includes(p) ? p : (s.pipelines[0] ?? "")));
      })
      .catch((e) => setError(errText(e)));
  }, []);
  useEffect(() => {
    if (!pipeline) return;
    let live = true;
    setMapping(null);
    setForm(null);
    setCheck(null);
    api
      .startInfo(pipeline)
      .then((i) => {
        if (!live) return;
        const f = startForm(i);
        setForm({ pipeline, fields: f.fields, base: {} });
        const from = handed?.pipeline === pipeline ? handed : null;
        const before = from && kept;
        setValues({ ...(before ? valuesFrom(f.fields, { ...f.base, ...before.shared }) : f.values), ...from?.values });
        if (before) setMapping(before.mapping);
        if (from?.field && docs.length) setMapping({ [from.field]: 1 }); // the column Text
      })
      .catch((e) => live && setError(errText(e)));
    return () => {
      live = false;
    };
  }, [pipeline]);

  // what was pasted or chosen, as rows
  useEffect(() => {
    if (kept) {
      setRead({ rows: kept.rows, header: true, how: "table", notes: [] });
      setHeader(true);
      return;
    }
    if (docs.length) {
      setRead(rowsOfFiles(docs));
      setHeader(true);
      setReadError(null);
      return;
    }
    if (!file && !text.trim()) {
      setRead(null);
      setReadError(null);
      return;
    }
    let live = true;
    setReading(true);
    const t = setTimeout(
      () => {
        api
          .readRows(file ?? text, file ? undefined : how)
          .then((r) => {
            if (!live) return;
            setRead(r);
            setHeader(r.header);
            setMapping(null);
            setReadError(null);
          })
          .catch((e) => {
            if (!live) return;
            setRead(null);
            setReadError(errText(e));
          })
          .finally(() => live && setReading(false));
      },
      file ? 0 : TYPING_MS,
    );
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [file, text, how, docs, kept]);
  useEffect(() => () => void adding.current++, []); // left the page: stop reading

  // what would run
  const ready = form?.pipeline === pipeline;
  const shared = form ? payloadFrom(form.fields, values, form.base) : null;
  const sharedText = JSON.stringify(shared);
  useEffect(() => {
    if (!read || !ready) {
      setCheck(null);
      return;
    }
    let live = true;
    const s = JSON.parse(sharedText) as { payload?: Record<string, unknown> };
    const t = setTimeout(() => {
      api
        .checkList({ pipeline, rows: read.rows, header, mapping, shared: s.payload ?? {} })
        .then((c) => {
          if (!live) return;
          setCheck(c);
          setError(null);
        })
        .catch((e) => {
          if (!live) return;
          setCheck(null);
          setError(errText(e));
        });
    }, 150);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [read, header, mapping, pipeline, ready, sharedText]);

  const bad = check ? check.rows - check.ready : 0;
  const same = check && form ? form.fields.filter((f) => !(f.key in check.mapping) && check.questions.some((q) => q.name === f.key)) : [];
  const addDocs = async (picked: File[]) => {
    const turn = ++adding.current;
    const got = [...docs];
    const wrong: string[] = [];
    setSkipped([]);
    setText("");
    setFile(null);
    setKept(null);
    setHow(undefined);
    if (!docs.length) setMapping(null);
    for (const [i, f] of picked.entries()) {
      if (got.length >= MAX_FILES) {
        wrong.push(`A list has at most ${MAX_FILES} files: ${filesWord(picked.length - i)} left out.`);
        break;
      }
      const big = tooBig(f);
      if (big) {
        wrong.push(big);
        continue;
      }
      setProgress(`${isPicture(f) ? "The AI is reading" : "Reading"} ${f.name} (${i + 1} of ${picked.length})…`);
      try {
        const t = await (isPicture(f) ? api.pictureText(f) : api.fileText(f));
        if (turn !== adding.current) return;
        const no = fileRefusal(f.name, t.text, got);
        if (no) wrong.push(no);
        else got.push(t);
      } catch (e) {
        if (turn !== adding.current) return;
        wrong.push(`${f.name}: ${e instanceof TypeError ? "the file couldn't be read. Is the engine running?" : errText(e)}`);
      }
    }
    setProgress(null);
    setDocs(got);
    setSkipped(wrong);
  };
  const clear = () => {
    adding.current++;
    setProgress(null);
    setFile(null);
    setDocs([]);
    setKept(null);
    setSkipped([]);
    setMapping(null);
  };
  const choose = (files: File[]) => {
    const f = files[0];
    if (!f || progress) return;
    if (docs.length || !holdsRows(files)) {
      void addDocs(files);
      return;
    }
    setSkipped([]);
    setKept(null);
    setMapping(null);
    setText("");
    setHow(undefined);
    setFile(f);
    if (!title.trim()) setTitle(f.name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " "));
  };
  const start = async () => {
    if (!read || !check || !shared || !("payload" in shared)) {
      setError(shared && "error" in shared ? shared.error : "Add some rows first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await api.startList({
        pipeline,
        rows: read.rows,
        header,
        mapping: check.mapping,
        shared: shared.payload,
        title: title.trim() || (docs.length ? filesWord(docs.length) : ""),
        at_once: atOnce,
        leave_out: bad > 0,
        request_key: key.current,
      });
      runsChanged();
      window.location.hash = `/lists/${r.id}`;
    } catch (e) {
      setError(errText(e));
      setBusy(false);
    }
  };

  return (
    <form
      className="list-new"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <h1>Run a list</h1>
      <p className="muted">One pipeline, once for every row: a reply to each message, a text for each product, a summary of each file.</p>
      <label className="field">
        <span className="field-name">Pipeline</span>
        <select value={pipeline} onChange={(e) => setPipeline(e.target.value)}>
          {[...pipelines]
            .sort((a, b) => pipelineTitle(a).localeCompare(pipelineTitle(b)))
            .map((p) => (
              <option key={p} value={p}>
                {pipelineTitle(p)}
              </option>
            ))}
        </select>
      </label>

      <section
        aria-labelledby="list-rows"
        className={over ? "over" : ""}
        onDragOver={(e) => {
          if (![...e.dataTransfer.types].includes("Files")) return;
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
        }}
        onDrop={(e) => {
          if (![...e.dataTransfer.types].includes("Files")) return;
          e.preventDefault();
          setOver(false);
          droppedFiles(e.dataTransfer)
            .then((f) => (f.length ? choose(f) : setSkipped(["There are no files in this folder."])))
            .catch(() => setSkipped(["This folder can't be read. Choose the files in it instead."]));
        }}
      >
        <h2 id="list-rows">Your rows</h2>
        {kept ? (
          <p className="list-file">
            <Icon name="again" /> The rows of <strong>{kept.title}</strong>
            <button type="button" className="link" onClick={clear}>
              Use something else
            </button>
          </p>
        ) : docs.length > 0 || progress ? (
          <div className="list-docs">
            {docs.length > 0 && (
              <ul className="file-list" aria-label="Your files">
                {docs.map((d, i) => (
                  <li key={i}>
                    <Icon name="check" /> <strong>{d.name}</strong> <span className="muted">{wordsText(d.words)}</span>{" "}
                    <button type="button" className="link" disabled={progress !== null} aria-label={`Remove ${d.name}`} onClick={() => setDocs(docs.filter((_, k) => k !== i))}>
                      Remove
                    </button>
                    {d.by && <span className="file-note">Read by {d.by}: check names and numbers below.</span>}
                    {d.notes.map((n) => (
                      <span key={n} className="file-note">
                        <Icon name="alert" /> {n}
                      </span>
                    ))}
                  </li>
                ))}
              </ul>
            )}
            <div className="row">
              <button type="button" className="link" disabled={progress !== null} onClick={() => picker.current?.click()}>
                <Icon name="paperclip" /> Add more files
              </button>
              <button type="button" className="link" onClick={clear}>
                Use something else
              </button>
            </div>
          </div>
        ) : file ? (
          <p className="list-file">
            <Icon name="paperclip" /> <strong>{file.name}</strong>
            <button type="button" className="link" onClick={clear}>
              Use something else
            </button>
          </p>
        ) : (
          <>
            <textarea
              rows={6}
              value={text}
              aria-label="Your rows"
              placeholder={"Paste cells from a spreadsheet, or one text per line.\nLonger texts: leave an empty line between them."}
              onChange={(e) => {
                setText(e.target.value);
                setHow(undefined);
              }}
            />
            <div className="row">
              <button type="button" className="link" onClick={() => picker.current?.click()}>
                <Icon name="paperclip" /> Add files
              </button>
              <span className="help">{over ? "Drop it here" : "One Excel or CSV file with your rows, or several files for one run each: Word, PDF, photos (your AI provider reads them). You can drop them here, a whole folder too."}</span>
            </div>
          </>
        )}
        <input
          ref={picker}
          type="file"
          hidden
          multiple
          accept={FILE_TYPES}
          onChange={(e) => {
            const picked = [...(e.target.files ?? [])];
            e.target.value = ""; // the same file can be chosen again
            choose(picked);
          }}
        />
        <div role="status">{progress && <span className="help">{progress}</span>}</div>
        {skipped.map((s) => (
          <p key={s} className="issue" role="alert">
            {s}
          </p>
        ))}
        {readError && (
          <p className="issue" role="alert">
            {readError}
          </p>
        )}
        {read && (
          <div className="list-read">
            <span role="status">{reading ? "Reading…" : docs.length ? `One run for each of ${filesWord(docs.length)}` : `${rowsWord(read.rows.length - (header ? 1 : 0))} found`}</span>
            {!file && !docs.length && !kept && (
              <label>
                Split by{" "}
                <select value={read.how} onChange={(e) => setHow(e.target.value as How)}>
                  {HOWS.map((h) => (
                    <option key={h.value} value={h.value}>
                      {h.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {read.rows.length > 1 && !docs.length && !kept && (
              <label>
                <input
                  type="checkbox"
                  checked={header}
                  onChange={(e) => {
                    setHeader(e.target.checked);
                    setMapping(null);
                  }}
                />{" "}
                The first row has the column names
              </label>
            )}
            {read.notes.map((n) => (
              <span key={n} className="help">
                {n}
              </span>
            ))}
          </div>
        )}
      </section>

      {read && check && (
        <>
          <section aria-labelledby="list-match">
            <h2 id="list-match">What each run gets</h2>
            <div className="list-match">
              {check.questions.map((q) => (
                <label key={q.name}>
                  <span>
                    {form?.fields.find((f) => f.key === q.name)?.label ?? q.label ?? q.name}
                    {!q.required && <span className="muted"> (optional)</span>}
                  </span>
                  <select
                    value={check.mapping[q.name] ?? ""}
                    onChange={(e) => setMapping(withColumn(check.mapping, q.name, e.target.value === "" ? null : Number(e.target.value)))}
                  >
                    <option value="">The same for every row</option>
                    {check.columns.map((c, i) => (
                      <option key={i} value={i}>
                        {header ? `Column: ${c}` : c}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            {same.length > 0 && (
              <div className="list-same">
                <h3>The same for every row</h3>
                <StartForm fields={same} values={values} onChange={setValues} />
              </div>
            )}
            <div className="list-scroll">
              <table>
                <caption>{check.rows > 5 ? `The first 5 of ${rowsWord(check.rows)}` : rowsWord(check.rows)}</caption>
                <thead>
                  <tr>
                    <th scope="col">Row</th>
                    {check.columns.map((c, i) => (
                      <th key={i} scope="col">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewRows({ rows: read.rows, header }).map((r, i) => (
                    <tr key={i}>
                      <td>{i + 1}</td>
                      {check.columns.map((_, c) => (
                        <td key={c}>
                          <span className="list-cell">{r[c]}</span>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          {check.problems.length > 0 && (
            <section className="list-problems" aria-labelledby="list-problems">
              <h2 id="list-problems">
                <Icon name="alert" /> {bad === 1 ? "One row can't run" : `${bad} rows can't run`}
              </h2>
              <ul>
                {check.problems.map((p, i) => (
                  <li key={i}>
                    Row {p.row}: {p.text}
                  </li>
                ))}
                {check.more_problems > 0 && <li>And {check.more_problems} more.</li>}
              </ul>
              {check.ready > 0 && <p className="help">Fix them above, or start without them.</p>}
            </section>
          )}
          <section aria-labelledby="list-start">
            <h2 id="list-start">Start</h2>
            <label className="field">
              <span className="field-name">Name this list (optional)</span>
              <input value={title} maxLength={120} placeholder="Customer messages, June" onChange={(e) => setTitle(e.target.value)} />
            </label>
            <label className="field">
              <span className="field-name">How many at a time</span>
              <select value={atOnce} onChange={(e) => setAtOnce(Number(e.target.value))}>
                {[1, 2, 3, 5, 10].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
              <span className="help">Runs that wait for your approval don't count.</span>
            </label>
            {needsSetup(check.setup) && check.setup && (
              <PreflightIssues
                setup={check.setup}
                pipeline={pipelineTitle(pipeline)}
                recheck={async () => {
                  const i = await api.startInfo(pipeline);
                  if (!needsSetup(i.setup)) setCheck({ ...check, setup: i.setup });
                  return i.setup ?? null;
                }}
              />
            )}
            <p className="help">{estimateText(check.estimate)}</p>
          </section>
        </>
      )}
      {(error || (check?.stopped_by && read)) && (
        <p className="issue" role="alert">
          {error ?? check?.stopped_by}
        </p>
      )}
      <div className="row list-foot">
        <a className="button-link" href="#/lists">
          Cancel
        </a>
        <button type="submit" className="primary" disabled={busy || progress !== null || !check || !!check.stopped_by || needsSetup(check.setup)}>
          {busy ? "Starting…" : check ? startWords(check, bad) : "Start"}
        </button>
      </div>
    </form>
  );
}
