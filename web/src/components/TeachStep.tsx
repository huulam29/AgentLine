// "Teach this step" (spec 036; engine: agentline/teach.py): under a result that a person corrected before
// approving, one lasting rule from that correction. The AI suggests it, the person decides.
import { useId, useState } from "react";
import { ApiError, api } from "../api";
import { stepTitle } from "../lib/titles";

const why = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

export function TeachStep({ runId, pipeline, node }: { runId: string; pipeline: string; node: string }) {
  const [rule, setRule] = useState<string | null>(null); // null: not asked yet
  const [oneOff, setOneOff] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const act = async (f: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await f();
    } catch (e) {
      setError(why(e));
    } finally {
      setBusy(false);
    }
  };
  const suggest = () =>
    act(async () => {
      try {
        const r = await api.teachSuggest(runId, node);
        setRule(r.rule ?? "");
        setOneOff(!r.rule);
      } catch (e) {
        setRule(""); // the person can still write the rule
        throw e;
      }
    });
  const add = () =>
    act(async () => {
      const r = await api.teachStep(pipeline, node, rule ?? "");
      setDone(r.added ? "Added. The step follows it from the next run on." : "The step already has this rule.");
    });

  if (done) return <p role="status">{done}</p>;
  if (rule === null)
    return (
      <p>
        <button type="button" onClick={() => void suggest()} disabled={busy} title="Asks the AI what your edit has in common with the next one (one small AI call)">
          {busy ? "Comparing the two versions…" : "Teach this step"}
        </button>{" "}
        so that you don't have to correct this again.
      </p>
    );
  return (
    <form
      className="teach-step"
      onSubmit={(e) => {
        e.preventDefault();
        void add();
      }}
    >
      <label htmlFor={id} className="field-name">
        What should {stepTitle(pipeline, node)} do from now on?
      </label>
      <textarea id={id} rows={2} autoFocus value={rule} maxLength={500} aria-describedby={`${id}-help`} onChange={(e) => setRule(e.target.value)} />
      <p className="help" id={`${id}-help`}>
        {oneOff
          ? "Your edit looks like a correction of this one text. Write a rule only if the step should always do something differently."
          : "Read it before you add it: it becomes part of this step's instructions, for every later run."}
      </p>
      <div className="row">
        <button type="submit" className="primary" disabled={busy || !rule.trim()}>
          Add to the instructions
        </button>
        <button type="button" className="link" onClick={() => setRule(null)} disabled={busy}>
          Cancel
        </button>
      </div>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
