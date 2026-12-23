// "Start from scratch" (phase 92): one screen that makes a pipeline of one AI step, with the
// questions it asks, an approval, and what happens to the result.
import { useEffect, useState } from "react";
import { api } from "../api";
import { newQuestion, questionProblems, toFields, type Question } from "../lib/questions";
import { QuestionsEditor } from "./QuestionsEditor";

export interface ScratchBody {
  title: string;
  task: string;
  fields: Record<string, unknown>;
  approve: boolean;
  then: { uses: string; to?: string } | null;
}

export function StartFromScratch({ onBack, onCreated }: { onBack: () => void; onCreated: (name: string) => void }) {
  const [title, setTitle] = useState("");
  const [task, setTask] = useState("");
  const [questions, setQuestions] = useState<Question[]>([{ ...newQuestion("Your text", "long"), required: true }]);
  const [approve, setApprove] = useState(true);
  const [then, setThen] = useState("");
  const [to, setTo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const problems = questionProblems(questions);
  useEffect(() => setError(null), [title, task, questions, then, to]);
  const create = async () => {
    setTried(true);
    setError(null);
    if (!title.trim()) return setError("Give the pipeline a name.");
    if (!task.trim()) return setError("Say what the AI should do.");
    if (problems.size) return setError("Look at the questions: one of them isn't finished.");
    if (then === "email.send" && !to.includes("@")) return setError("Say which email address it goes to.");
    setBusy(true);
    try {
      const made = await api.createPipeline({
        title,
        task,
        fields: toFields(questions).fields,
        approve,
        then: then ? { uses: then, ...(then === "email.send" && { to: to.trim() }) } : null,
      });
      onCreated(made.name);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <form
      className="scratch"
      onSubmit={(e) => {
        e.preventDefault();
        void create();
      }}
    >
      <label className="field">
        <span className="field-name">What do you call it?</span>
        <input autoFocus value={title} maxLength={120} placeholder="Weekly newsletter" onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label className="field">
        <span className="field-name">What should the AI do?</span>
        <textarea
          rows={5}
          value={task}
          placeholder={"Write a short, friendly newsletter from my notes.\nStart with the most important news. At most 300 words."}
          onChange={(e) => setTask(e.target.value)}
        />
        <span className="help">Say it as you would to a new colleague: what to make, for whom, how long, and what to avoid.</span>
      </label>
      <section aria-labelledby="scratch-questions">
        <h3 id="scratch-questions">What will you give it each time?</h3>
        <QuestionsEditor questions={questions} onChange={setQuestions} problems={tried ? problems : undefined} />
      </section>
      <label>
        <input type="checkbox" checked={approve} onChange={(e) => setApprove(e.target.checked)} /> Stop for my approval before anything else happens
      </label>
      <div className="scratch-then">
        <label className="field">
          <span className="field-name">And then?</span>
          <select value={then} onChange={(e) => setThen(e.target.value)}>
            <option value="">Nothing more: I'll read it here</option>
            <option value="file.save">Save it as a file on this computer</option>
            <option value="email.send">Send it by email</option>
          </select>
        </label>
        {then === "email.send" && (
          <label className="field">
            <span className="field-name">To</span>
            <input type="email" value={to} placeholder="name@example.com" onChange={(e) => setTo(e.target.value)} />
          </label>
        )}
      </div>
      {then === "email.send" && !approve && (
        <p className="help" role="status">
          Without approval, the email goes out before anybody has read it.
        </p>
      )}
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
      <div className="modal-foot">
        <button type="button" onClick={onBack} disabled={busy} data-esc>
          Back
        </button>
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
    </form>
  );
}
