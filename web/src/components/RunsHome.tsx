// What the Runs page shows before a run is picked (phase 66): what to do next, in one sentence.
import { useEffect, useState } from "react";
import { api } from "../api";
import { startRun } from "./Home";

export function RunsHome() {
  const [state, setState] = useState<"loading" | "no-pipelines" | "no-runs" | "runs">("loading");
  useEffect(() => {
    Promise.all([api.runs("", 1), api.pipelines()])
      .then(([r, p]) => setState(r.runs.length ? "runs" : p.pipelines.length ? "no-runs" : "no-pipelines"))
      .catch(() => setState("runs"));
  }, []);
  if (state === "loading") return null;
  if (state === "no-pipelines")
    return (
      <div className="empty-state">
        <h2>No runs yet</h2>
        <p className="muted">Make a pipeline from a template first, then run it here.</p>
        <a className="button-link" href="#/pipelines">
          Make a pipeline
        </a>
      </div>
    );
  if (state === "no-runs")
    return (
      <div className="empty-state">
        <h2>No runs yet</h2>
        <p className="muted">Start a run of one of your pipelines and follow each step here.</p>
        <button type="button" className="primary" onClick={() => startRun()}>
          Start a run
        </button>
      </div>
    );
  return (
    <div className="empty-state">
      <p className="muted">Pick a run from the list to see its steps and result, or start a new one.</p>
      <button type="button" onClick={() => startRun()}>
        Start a run
      </button>
    </div>
  );
}
