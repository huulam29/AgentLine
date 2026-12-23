// First-run setup (api/setup.py), one step since phase 66: "Connect an AI provider", the same
// steps as Settings > Models > Add models (AddModelsFlow). The AI tool (harness) the Chat uses is
// picked silently (lib/setup.ts defaultChoice: the built-in one when it can run) and stays
// changeable in Settings > AI tools. Then it offers the starter pipeline's Start run. Shown on the
// first run and whenever no AI tool can run, in the browser and in the Mac app; it can be
// skipped, and Settings > General opens it again (OPEN_SETUP_EVENT).
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { SETTINGS_CHANGED_EVENT } from "../lib/ai";
import { modelGroups, sourceTitle } from "../lib/models";
import { OPEN_SETUP_EVENT, connected, defaultChoice, needsChoice, type SetupStep } from "../lib/setup";
import { findStarter, suggestName, takenNames } from "../lib/templates";
import type { Settings as SettingsData, SetupStatus } from "../types";
import { AddModelsFlow } from "./settings/AddModelsDialog";

const STARTER = "summarize-and-approve";
const SKIPPED = "agentline:setup-skipped";

/** Skipped in this window: a reload while looking around doesn't ask again. The pages still say
 * "Needs an AI provider", and a new window asks. */
function skippedHere(): boolean {
  try {
    return sessionStorage.getItem(SKIPPED) !== null;
  } catch {
    return false;
  }
}
function rememberSkip(): void {
  try {
    sessionStorage.setItem(SKIPPED, "1");
  } catch {
    // private window: it asks again after a reload
  }
}

export function SetupDialog({ onDone }: { onDone: () => void }) {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [step, setStep] = useState<SetupStep>("connect");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [returning, setReturning] = useState(false); // opened by something that waits for it
  const [flow, setFlow] = useState(0); // bumped to start Add models over
  const modal = useRef<HTMLDivElement>(null);
  useEffect(() => {
    modal.current?.scrollTo({ top: 0 });
  }, [step]);

  const load = (force: boolean) =>
    api
      .setup()
      .then((s) => {
        setStatus(s);
        if (force || (s.needs_setup && !skippedHere())) {
          setStep("connect");
          setOpen(true);
        }
      })
      .catch(() => setStatus(null)); // an older engine: no popup
  useEffect(() => {
    void load(false);
    const again = (e: Event) => {
      setReturning(!!(e as CustomEvent<{ returning?: boolean } | null>).detail?.returning);
      setFlow((n) => n + 1);
      void load(true);
    };
    window.addEventListener(OPEN_SETUP_EVENT, again);
    return () => window.removeEventListener(OPEN_SETUP_EVENT, again);
  }, []);

  const reloadSettings = () =>
    api
      .settings()
      .then(setSettings)
      .catch(() => setSettings(null));
  useEffect(() => {
    if (open && step === "connect") void reloadSettings();
  }, [open, step]);

  if (!open || !status) return null;

  const run = async <T,>(id: string, op: () => Promise<T>): Promise<T | null> => {
    setBusy(id);
    setError(null);
    try {
      return await op();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      return null;
    } finally {
      setBusy(null);
    }
  };

  /** Save the AI tool the Chat uses without asking, then show "You're connected". */
  const finish = async (s: SetupStatus) => {
    if (needsChoice(s)) {
      const d = defaultChoice(s);
      if (!d) return;
      const saved = await run("choice", () => api.setupChoice(d.harness.id, d.model || undefined));
      if (!saved) return;
      setStatus(saved);
      onDone();
    }
    if (returning) {
      setOpen(false);
      window.dispatchEvent(new Event(SETTINGS_CHANGED_EVENT));
      return;
    }
    setStep("done");
  };

  /** A provider connected or its models added: refresh, and move on once an AI tool can run. */
  const changed = async (advance: boolean): Promise<boolean> => {
    void reloadSettings();
    const s = await run("sources", () => api.setup());
    if (!s) return false;
    setStatus(s);
    if (!advance || !defaultChoice(s)) return false;
    await finish(s);
    return true;
  };

  const skipAll = async () => {
    await run("dismiss", () => api.setupDismiss());
    rememberSkip();
    setOpen(false);
  };

  const tryStarter = async () => {
    const name = await run("starter", async () => {
      const list = (await api.pipelines()).pipelines;
      const have = findStarter(list, STARTER);
      if (have) return have.name;
      return (await api.createFromTemplate(STARTER, suggestName(STARTER, takenNames(list)))).name;
    });
    if (!name) return;
    setOpen(false);
    onDone();
    window.location.hash = "/runs/new";
  };

  const choice = defaultChoice(status);
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="setup-title">
      <div className="modal" ref={modal}>
        {step === "connect" ? (
          <>
            <h2 id="setup-title">Connect an AI provider</h2>
            <p className="muted">
              Agentline needs an AI to do the work. Sign in with your Claude subscription, paste an API key from
              OpenRouter, Anthropic or OpenAI, or use Ollama on this computer. One is enough. Keys stay on this
              computer and are never shown again.
            </p>
            {settings ? (
              <>
                <ConnectedSources data={settings} />
                <div className="add-models setup-add-models">
                  <AddModelsFlow
                    key={flow}
                    embedded
                    data={settings}
                    start={{}}
                    onApplied={(r) => {
                      setSettings(r);
                      void changed(true);
                    }}
                    onReload={() => void changed(false)}
                    onConnected={() => changed(true)}
                    onClose={() => setFlow((n) => n + 1)}
                  />
                </div>
              </>
            ) : (
              <p className="muted">Loading…</p>
            )}
          </>
        ) : (
          <div className="setup-done">
            <h2 id="setup-title">You&apos;re connected</h2>
            <p className="muted">
              {choice
                ? `The Chat uses ${choice.harness.title}${choice.model ? ` with ${choice.model}` : ""}. `
                : ""}
              You can change the AI tool and models in Settings.
            </p>
            <p>
              Try the starter pipeline: paste some text, an AI summarizes it, and you approve the summary.
            </p>
          </div>
        )}
        {error && <p className="issue">{error}</p>}
        <div className="modal-foot">
          {step === "connect" ? (
            <>
              <button type="button" disabled={busy !== null} onClick={() => void skipAll()}>
                {(status.ready && !status.needs_setup) || returning ? "Close" : "Skip for now"}
              </button>
              <span className="grow" />
              {connected(status) && choice && (
                <button type="button" className="primary" disabled={busy !== null} onClick={() => void finish(status)}>
                  Continue
                </button>
              )}
            </>
          ) : (
            <>
              <button type="button" disabled={busy !== null} onClick={() => setOpen(false)}>
                Close
              </button>
              <span className="grow" />
              <button type="button" className="primary" disabled={busy !== null} onClick={() => void tryStarter()}>
                {busy === "starter" ? "Opening…" : "Try the starter pipeline"}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/** Step 1: the sources already connected, with their model counts. */
function ConnectedSources({ data }: { data: SettingsData }) {
  const groups = modelGroups(data);
  if (!groups.length) return null;
  return (
    <ul className="setup-connected small" aria-label="connected sources">
      {groups.map((g) => (
        <li key={g.provider.name}>
          <span className="source-ok">
            <span className="dot" aria-hidden="true" />
            {sourceTitle(g.provider)}
          </span>{" "}
          <span className="muted">
            {g.models.length} model{g.models.length === 1 ? "" : "s"}
          </span>
        </li>
      ))}
    </ul>
  );
}
