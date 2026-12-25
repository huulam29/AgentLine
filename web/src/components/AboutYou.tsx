// Settings > General: what every AI step should know about you (spec 033; engine: agentline/aboutyou.py).
import { useEffect, useId, useState } from "react";
import { ApiError, api } from "../api";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : String((e as Error).message ?? e));
const HINT = `I run a small bakery with two shops in Leeds.
Write in British English, short and friendly, no exclamation marks.
Prices include VAT. Our opening hours are 7 to 4.`;

export function AboutYou() {
  const [saved, setSaved] = useState<{ text: string; max: number } | null>(null);
  const [draft, setDraft] = useState("");
  const [msg, setMsg] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const id = useId();
  useEffect(() => {
    api
      .aboutYou()
      .then((r) => {
        setSaved(r);
        setDraft(r.text);
      })
      .catch((e) => setMsg({ text: errText(e), bad: true }));
  }, []);
  const over = saved ? draft.trim().length - saved.max : 0;
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.putAboutYou(draft);
      setSaved(r);
      setDraft(r.text);
      setMsg({ text: r.text ? "Saved. AI steps use it from now on." : "Saved. AI steps get nothing extra." });
    } catch (e) {
      setMsg({ text: errText(e), bad: true });
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="about-you" aria-labelledby={`${id}-t`}>
      <h3 id={`${id}-t`}>About you and your work</h3>
      <p className="small" id={`${id}-h`}>
        Every AI step in every pipeline reads this, and so does the Chat: who you are, how you like things written, facts that keep coming
        back. It is sent to your AI provider, so leave out passwords and anything private.
      </p>
      <textarea
        rows={6}
        value={draft}
        disabled={!saved}
        placeholder={HINT}
        aria-labelledby={`${id}-t`}
        aria-describedby={`${id}-h`}
        aria-invalid={over > 0 || undefined}
        onChange={(e) => {
          setDraft(e.target.value);
          setMsg(null);
        }}
      />
      <div className="row">
        <button type="button" className="primary" disabled={!saved || busy || over > 0 || draft.trim() === saved.text} onClick={() => void save()}>
          {busy ? "Saving…" : "Save"}
        </button>
        {over > 0 ? (
          <span className="small issue" role="alert">
            {over} characters too many. Every AI step reads all of it, so keep what matters most.
          </span>
        ) : (
          msg && (
            <span className={`small ${msg.bad ? "issue" : "muted"}`} role={msg.bad ? "alert" : "status"}>
              {msg.text}
            </span>
          )
        )}
      </div>
    </section>
  );
}
