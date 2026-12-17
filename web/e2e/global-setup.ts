import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "..");
const repo = path.resolve(web, "..");
const venvBin = path.join(repo, ".venv", process.platform === "win32" ? "Scripts" : "bin");
// AI tools that would make setup look different on a developer's machine than in CI
const AI_CLIS = ["claude", "codex", "aider", "opencode", "hermes"];

function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const s = createServer();
    s.once("error", reject);
    s.listen(0, "127.0.0.1", () => {
      const a = s.address();
      s.close(() => (typeof a === "object" && a ? resolve(a.port) : reject(new Error("no port"))));
    });
  });
}

/** PATH without the folders that hold an AI CLI, so only the stand-in model is offered. */
function pathWithoutAiClis(): string {
  return (process.env.PATH ?? "")
    .split(path.delimiter)
    .filter((dir) => {
      try {
        return !readdirSync(dir).some((f) => AI_CLIS.includes(f.replace(/\.(cmd|exe)$/i, "")));
      } catch {
        return true;
      }
    })
    .join(path.delimiter);
}

/** Resolves with the first match of `re` in the process's output; rejects when it exits. */
function waitFor(proc: ChildProcess, re: RegExp, what: string, ms = 60_000): Promise<RegExpMatchArray> {
  return new Promise((resolve, reject) => {
    let seen = "";
    const timer = setTimeout(() => reject(new Error(`${what}: no ready line in ${ms} ms:\n${seen}`)), ms);
    const on = (chunk: Buffer) => {
      seen += chunk.toString();
      const m = seen.match(re);
      if (m) {
        clearTimeout(timer);
        resolve(m);
      }
    };
    proc.stdout?.on("data", on);
    proc.stderr?.on("data", on);
    proc.once("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`${what} exited (${code}) before it was ready:\n${seen}`));
    });
  });
}

function stop(proc: ChildProcess | undefined): Promise<void> {
  if (!proc || proc.exitCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    const kill = setTimeout(() => proc.kill("SIGKILL"), 10_000);
    proc.once("exit", () => {
      clearTimeout(kill);
      resolve();
    });
    proc.kill("SIGTERM");
  });
}

export default async function globalSetup(): Promise<() => Promise<void>> {
  const dist = path.join(web, "dist", "index.html");
  if (!existsSync(dist)) throw new Error("web/dist is missing: run `npm run build` first");
  const agentline = path.join(venvBin, "agentline");
  const python = path.join(venvBin, "python");
  if (!existsSync(agentline) || !existsSync(python))
    throw new Error(`no ${agentline}: run \`uv sync --extra server\` in ${repo} first`);

  const scratch = mkdtempSync(path.join(tmpdir(), "agentline-e2e-"));
  const home = path.join(scratch, "home");
  const procs: ChildProcess[] = [];
  const teardown = async () => {
    for (const p of procs.reverse()) await stop(p);
    if (!process.env.AGENTLINE_E2E_KEEP) rmSync(scratch, { recursive: true, force: true });
  };
  try {
    const fake = spawn(python, ["-I", path.join(here, "fake_llm.py")], { stdio: ["ignore", "pipe", "pipe"] });
    procs.push(fake);
    const llmPort = (await waitFor(fake, /port (\d+)/, "fake model API"))[1];

    // The built-in OpenRouter source, pointed at the stand-in; its key is a test value.
    const toml = path.join(home, "agentline.toml");
    mkdirSync(home, { recursive: true });
    writeFileSync(
      toml,
      [
        "[providers.openrouter]",
        'type = "openai-compatible"',
        `base_url = "http://127.0.0.1:${llmPort}"`,
        'api_key_env = "OPENROUTER_API_KEY"',
        "",
      ].join("\n"),
    );
    const port = await freePort();
    const serve = spawn(agentline, ["serve", "--port", String(port)], {
      cwd: scratch, // an empty folder: serve keeps everything in the data folder
      stdio: ["ignore", "pipe", "pipe"],
      env: {
        ...process.env,
        PATH: pathWithoutAiClis(),
        AGENTLINE_HOME: home,
        AGENTLINE_WEB_DIST: path.join(web, "dist"),
        OPENROUTER_API_KEY: "test-key-not-real",
        AGENTLINE_TRIAGE: "off",
        AGENTLINE_REVIEW: "off",
        AGENTLINE_ADVISOR: "off",
        AGENTLINE_RUNCHAT: "off",
        AGENTLINE_TELEMETRY: "off",
      },
    });
    procs.push(serve);
    const m = await waitFor(serve, /open (http:\/\/\S+)\/#token=(\S+)/, "agentline serve");
    process.env.AGENTLINE_E2E_URL = m[1];
    process.env.AGENTLINE_E2E_TOKEN = m[2];
    process.env.AGENTLINE_E2E_HOME = home;
  } catch (e) {
    await teardown();
    throw e;
  }
  return teardown;
}
