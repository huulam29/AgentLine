import { expect, test, type Page } from "@playwright/test";

// The first-use path a newcomer takes, end to end against a real engine (global-setup.ts):
// sign in with the link `serve` prints, finish setup, create the starter from the gallery,
// run it with text, approve and read the Result; then a second run rejected is a calm outcome.

const url = () => process.env.AGENTLINE_E2E_URL ?? "";
const token = () => process.env.AGENTLINE_E2E_TOKEN ?? "";
const TEXT = "Notes from the budget meeting: travel costs go down 20%, hiring stays on plan.";

async function api(page: Page, path: string): Promise<unknown> {
  const r = await page.request.get(`${url()}${path}`, { headers: { Authorization: `Bearer ${token()}` } });
  expect(r.ok(), `${path}: ${r.status()}`).toBeTruthy();
  return r.json();
}

async function startRun(page: Page): Promise<void> {
  await page.goto(`${url()}/#/runs/new`);
  const dialog = page.getByRole("dialog", { name: "Start a run" });
  await expect(dialog.getByRole("combobox")).toHaveValue("summarize-and-approve");
  await dialog.getByRole("textbox", { name: "Text to summarize" }).fill(TEXT);
  await dialog.getByRole("button", { name: "Start" }).click();
  await expect(dialog).toBeHidden();
}

test.describe.configure({ mode: "serial" });

test("first use: set up, create the starter, run it and approve", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);

  // Setup: the OpenRouter key is already there (a test value), so Continue finishes it.
  const setup = page.getByRole("dialog", { name: "Connect an AI provider" });
  await expect(setup.getByRole("list", { name: "connected sources" })).toContainText("OpenRouter");
  await setup.getByRole("button", { name: "Continue" }).click();
  const done = page.getByRole("dialog", { name: "You're connected" });
  // never a rate-limited free model by default
  await expect(done).toContainText("Built-in with haiku-openrouter");
  await done.getByRole("button", { name: "Close" }).click();
  await expect(done).toBeHidden();

  // The gallery: the starter, named as suggested.
  await page.getByRole("button", { name: "Use this: Summarize and approve" }).click();
  await expect(page.getByRole("textbox", { name: "Name your pipeline" })).toHaveValue("summarize-and-approve");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/#\/pipelines\/summarize-and-approve/);

  await startRun(page);
  const approval = page.getByRole("group", { name: "Approval for approve" }).first();
  await expect(approval).toBeVisible();
  await expect(approval).toContainText("Quarterly budget review");
  await approval.getByRole("button", { name: "Approve" }).click();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByRole("heading", { name: "Result" })).toBeVisible();
  await expect(result).toContainText("Quarterly budget review");
  await expect(result).toContainText("The team reviewed the budget and agreed to cut travel costs.");
  await expect(result).toContainText("Travel costs go down 20%");
  await expect(result).toContainText("Send the new travel policy by Friday");
});

test("a provider connected from Start a run keeps the run you were starting", async ({ page }) => {
  const key = `${url()}/api/secrets/OPENROUTER_API_KEY`;
  const headers = { Authorization: `Bearer ${token()}` };
  // the engine got the key from its environment: replace it with a saved one, then take that out
  await page.request.put(key, { headers, data: { value: "to-remove" } });
  expect((await page.request.delete(key, { headers })).ok()).toBeTruthy();
  try {
    await page.addInitScript(() => sessionStorage.setItem("agentline:setup-skipped", "1"));
    await page.goto(`${url()}/#token=${token()}`);
    await page.goto(`${url()}/#/runs/new`);
    const start = page.getByRole("dialog", { name: "Start a run" });
    await expect(start).toContainText("needs an AI to do its work");
    await start.getByRole("button", { name: "Connect an AI provider" }).click();
    const setup = page.getByRole("dialog", { name: "Connect an AI provider" });
    await setup.getByRole("button", { name: /^OpenRouter/ }).click();
    await expect(setup.getByRole("link", { name: /openrouter.ai/ })).toBeVisible();
    await setup.getByLabel("OpenRouter API key").fill("  sk-or-e2e ");
    await page.keyboard.press("Enter");
    await expect(setup).toBeHidden();
    await expect(start.getByRole("textbox", { name: "Text to summarize" })).toBeVisible();
  } finally {
    await page.request.put(key, { headers, data: { value: "test-key-not-real" } });
  }
});

test("a rejected run shows Rejected and opens no Problem", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await startRun(page);
  const approval = page.getByRole("group", { name: "Approval for approve" }).first();
  await expect(approval).toBeVisible();
  await approval.getByRole("textbox", { name: "What should change, or a note" }).fill("Too vague");
  await approval.getByRole("button", { name: "Reject" }).click();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByRole("heading", { name: "Rejected", exact: true })).toBeVisible();
  await expect(result).toContainText("Too vague");

  const issues = (await api(page, "/api/issues")) as { issues?: unknown[] };
  expect(issues.issues ?? []).toEqual([]);
  const runs = (await api(page, "/api/runs")) as { runs: { status: string }[] };
  expect(runs.runs.map((r) => r.status).sort()).toEqual(["done", "rejected"]);
});

test("asking for changes on an approval starts a run that knows the last result", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await startRun(page);
  const approval = page.getByRole("group", { name: "Approval for approve" }).first();
  await expect(approval).toBeVisible();
  const first = page.url();
  await approval.getByRole("textbox", { name: "What should change, or a note" }).fill("Shorter, please");
  await approval.getByRole("button", { name: "Ask for changes" }).click();
  await expect(page).not.toHaveURL(first);
  await expect(approval).toBeVisible(); // the new run asks again

  const id = page.url().split("/runs/")[1];
  const { run } = (await api(page, `/api/runs/${id}`)) as { run: { payload: { feedback: string; last_result: Record<string, string> } } };
  expect(run.payload.feedback).toBe("Shorter, please");
  expect(Object.values(run.payload.last_result)[0]).toContain("Quarterly budget review");
  const old = (await api(page, `/api/runs/${first.split("/runs/")[1]}`)) as { run: { status: string } };
  expect(old.run.status).toBe("rejected");
});

test("run again starts with the same answers, and a photo's text goes into the box", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await startRun(page);
  await expect(page.getByRole("group", { name: "Approval for approve" }).first()).toBeVisible();
  await page.getByRole("group", { name: "Approval for approve" }).first().getByRole("button", { name: "Approve" }).click();
  await page.getByRole("button", { name: "Run again", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Start a run" });
  const text = dialog.getByRole("textbox", { name: "Text to summarize" });
  await expect(text).toHaveValue(TEXT);

  await text.fill("");
  const photo = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = c.height = 40;
    c.getContext("2d")!.fillRect(5, 5, 20, 20);
    return c.toDataURL("image/png").split(",")[1];
  });
  await dialog.locator("input[type=file]").setInputFiles({ name: "receipt.png", mimeType: "image/png", buffer: Buffer.from(photo, "base64") });
  await expect(dialog).toContainText("Read by haiku-openrouter");
  await expect(text).toHaveValue("Maple Bakery\nTOTAL | 12.40");
});

test("correcting the draft before approving makes my version the result", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await startRun(page);
  const approval = page.getByRole("group", { name: "Approval for approve" }).first();
  await approval.getByRole("button", { name: "Edit", exact: true }).click();
  await approval.getByRole("textbox", { name: "Title", exact: true }).fill("My own words");
  await approval.getByRole("button", { name: "Approve with my edits" }).click();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result).toContainText("My own words");
  await expect(result).toContainText("before it was approved");
  await result.getByText("What the AI had written").click();
  await expect(result).toContainText("Quarterly budget review");
});

test("start from scratch: a pipeline that is ready to run", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await expect(page.getByRole("link", { name: "Today" })).toBeVisible();
  await page.goto(`${url()}/#/pipelines?new`);
  await page.getByRole("button", { name: "Start from scratch" }).click();
  await page.getByLabel("What do you call it?").fill("Tóm tắt nhanh");
  await page.getByLabel("What should the AI do?").fill("Say what this text is about in one sentence.");
  await page.getByRole("button", { name: "Create", exact: true }).click();

  await expect(page.getByText("Asks for: Your text")).toBeVisible();
  await expect(page.locator(".steps-view .step")).toHaveCount(2);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Start a run" });
  await expect(dialog.getByLabel("Pipeline")).toContainText("Tóm tắt nhanh");
  await expect(dialog.getByLabel("Your text")).toBeVisible();
});

test("Escape asks before it throws away what was typed", async ({ page }) => {
  let keep = true;
  const asked: string[] = [];
  page.on("dialog", (d) => {
    asked.push(d.message());
    void (keep ? d.dismiss() : d.accept());
  });
  await page.goto(`${url()}/#token=${token()}`);
  await expect(page.getByRole("link", { name: "Today" })).toBeVisible();
  await page.goto(`${url()}/#/runs/new`);
  const dialog = page.getByRole("dialog", { name: "Start a run" });
  const text = dialog.getByRole("textbox").first();
  await text.fill("My notes");
  await text.press("Escape");
  await expect(text).toHaveValue("My notes");
  keep = false;
  await text.press("Escape");
  await expect(dialog).toBeHidden();
  expect(asked).toHaveLength(2);
});

test("a pipeline changed in another tab: save mine, or open the newer one", async ({ page, context }) => {
  const open = async (p: Page) => {
    await p.goto(`${url()}/#token=${token()}`);
    await expect(p.getByRole("link", { name: "Today" })).toBeVisible();
    await p.goto(`${url()}/#/pipelines/summarize-and-approve/pipeline`);
    await p.getByRole("button", { name: "YAML" }).click();
    return p.locator("textarea, .cm-content").first();
  };
  const other = await context.newPage();
  const mine = await open(page);
  const theirs = await open(other);
  const text = await mine.inputValue();
  const save = (p: Page) => p.getByRole("button", { name: "Save YAML" });
  const saved = async () => ((await api(page, "/api/pipelines/summarize-and-approve/pipeline")) as { source: string }).source;

  await theirs.fill(`${text}# theirs\n`);
  await save(other).click();
  await expect.poll(saved).toContain("# theirs");
  await mine.fill(`${text}# mine\n`);
  await save(page).click();
  await expect(page.getByText("changed somewhere else")).toBeVisible();
  expect(await saved()).toContain("# theirs");
  await page.getByRole("button", { name: "Save mine" }).click();
  await expect(page.getByText("changed somewhere else")).toBeHidden();
  await expect.poll(saved).toContain("# mine");

  await theirs.fill(`${text}# theirs again\n`);
  await save(other).click();
  await other.getByRole("button", { name: "Drop mine" }).click();
  await expect(other.getByText("changed somewhere else")).toBeHidden();
  expect(await saved()).toContain("# mine");
});

test("correct a draft, teach the step, ask for a change and go back a version", async ({ page }) => {
  await page.goto(`${url()}/#token=${token()}`);
  await expect(page.getByRole("link", { name: "Today" })).toBeVisible();
  await startRun(page);
  const approval = page.getByRole("group", { name: "Approval for approve" }).first();
  await approval.getByRole("button", { name: "Edit", exact: true }).click();
  await approval.getByRole("textbox", { name: "Title" }).fill("Budget: what we decided");
  await approval.getByRole("button", { name: "Approve with my edits" }).click();
  const result = page.getByRole("region", { name: "Result" });
  await expect(result).toContainText("Budget: what we decided");

  await page.getByRole("button", { name: "Teach this step" }).click();
  await expect(page.getByRole("textbox", { name: /from now on/ })).toHaveValue("Write 'percent', never the sign.");
  await page.getByRole("button", { name: "Add to the instructions" }).click();
  await expect(page.getByText(/^Added/)).toBeVisible();

  const first = page.url();
  await page.getByRole("button", { name: "Ask for changes" }).click();
  await page.getByLabel("What should change?").fill("Make it shorter");
  await page.getByRole("button", { name: "Make the changes" }).click();
  await page.waitForURL((u) => u.href !== first);
  await page.getByRole("group", { name: "Approval for approve" }).first().getByRole("button", { name: "Approve", exact: true }).click();
  await expect(result).toContainText("Travel costs are cut.");
  const versions = page.getByRole("navigation", { name: "Versions of this result" });
  await expect(versions).toContainText("Version 1, with this change: Make it shorter");
  await versions.getByRole("link", { name: "Version 1" }).click();
  await expect(page).toHaveURL(first);
  await expect(result).toContainText("Budget: what we decided");
});

test("several files at once: one run per file", async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem("agentline:setup-skipped", "1"));
  await page.goto(`${url()}/#token=${token()}`);
  await page.goto(`${url()}/#/lists/new`);
  await page.getByRole("combobox", { name: "Pipeline" }).selectOption("summarize-and-approve");
  await page.locator('.list-new input[type="file"]').setInputFiles([
    { name: "march.rtf", mimeType: "application/rtf", buffer: Buffer.from("{\\rtf1\\ansi March notes: travel costs go down.}") },
    { name: "april.txt", mimeType: "text/plain", buffer: Buffer.from("April notes: hiring stays on plan.") },
    { name: "empty.txt", mimeType: "text/plain", buffer: Buffer.from("") },
  ]);
  const files = page.getByRole("list", { name: "Your files" });
  await expect(files.getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("alert").filter({ hasText: "empty.txt" })).toBeVisible();
  // the text answers the pipeline's question without any matching by hand
  await expect(page.getByRole("combobox", { name: "Text to summarize" })).toHaveValue("1");
  await expect(page.getByRole("cell", { name: "March notes: travel costs go down." })).toBeVisible();
  await page.getByRole("button", { name: "Start 2 runs" }).click();
  await expect(page).toHaveURL(/#\/lists\/l[0-9a-f]{8}/);
  await expect(page.getByRole("heading", { name: "2 files" })).toBeVisible();
  await expect(page.getByText("0 of 2 done, 2 need you")).toBeVisible();

  // one answer from the list: what is approved goes on together
  await page.getByRole("link", { name: "Go through the 2 that wait for you" }).click();
  await page.getByRole("group", { name: "Approval for approve" }).first().getByRole("button", { name: "Approve" }).click();
  await page.getByRole("navigation", { name: "This run's list" }).getByRole("link", { name: "2 files" }).click();
  await page.getByRole("button", { name: "Use the results in another pipeline" }).click();
  const next = page.getByRole("dialog", { name: "Start a run" });
  await next.getByRole("combobox").selectOption("summarize-and-approve");
  await expect(next).toContainText('1 result of "2 files" is in "Text to summarize".');
  await expect(next.getByRole("textbox", { name: "Text to summarize" })).toHaveValue(/^# 2 files\n\n## march\.rtf\n\n/);
  await next.getByRole("button", { name: "Cancel" }).click();

  // once it is done, the same rows again
  await page.getByRole("link", { name: "Read and decide the one that waits" }).click();
  await page.getByRole("group", { name: "Approval for approve" }).first().getByRole("button", { name: "Approve" }).click();
  await page.getByRole("navigation", { name: "This run's list" }).getByRole("link", { name: "2 files" }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  const zip = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /A Word file for each/ }).click();
  expect((await zip).suggestedFilename()).toBe("2 files.zip");
  await page.getByTitle("Opens Run a list with the same rows and answers").click();
  await expect(page.getByText("The rows of 2 files")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Text to summarize" })).toHaveValue("1");
  await expect(page.getByRole("button", { name: "Start 2 runs" })).toBeEnabled();

  // the old rows can be put aside
  await page.getByRole("button", { name: "Use something else" }).click();
  await expect(page.getByText("The rows of 2 files")).toBeHidden();

  // the same from Start a run: the files are already read
  await page.goto(`${url()}/#/runs/new`);
  const dialog = page.getByRole("dialog", { name: "Start a run" });
  await dialog.getByRole("combobox").selectOption("summarize-and-approve");
  await dialog.locator("input[type=file]").setInputFiles([
    { name: "one.txt", mimeType: "text/plain", buffer: Buffer.from("First letter.") },
    { name: "two.txt", mimeType: "text/plain", buffer: Buffer.from("Second letter.") },
  ]);
  await dialog.getByRole("button", { name: "Run it once for each file" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("list", { name: "Your files" }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Start 2 runs" })).toBeEnabled();
});

test("on a phone every page fits its width, and the Chat has room", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${url()}/#token=${token()}`);
  await expect(page.getByRole("button", { name: "Chat" })).toBeVisible();
  const settings = ["models", "agents", "mcp", "skills", "chat", "people", "general"].map((t) => `settings?tab=${t}`);
  const pages = ["today", "pipelines", "runs", "approvals", "scheduled", "lists", "problems", "insights", "costs", "lessons", "logs", ...settings];
  const going = new Set<unknown>(); // by request: one that began earlier must not count as another's end
  let last = 0;
  const ended = (r: unknown) => (going.delete(r), (last = Date.now()));
  page.on("request", (r) => (going.add(r), (last = Date.now()))).on("requestfinished", ended).on("requestfailed", ended);
  const settled = () => going.size === 0 && Date.now() - last > 150;
  for (const p of pages) {
    await page.goto(`${url()}/#/${p}`);
    await expect(page.getByText("Loading…")).toHaveCount(0);
    await expect.poll(settled, { intervals: [50] }).toBe(true); // what comes late can be the wide part
    // nothing scrolls sideways but what is meant to: tabs, wide tables, the log
    const wide = await page.evaluate(() =>
      [document.documentElement, ...document.querySelectorAll(".app *")]
        .filter((e) => e.scrollWidth > e.clientWidth + 1 && !/hidden|clip|visible/.test(getComputedStyle(e).overflowX) && !e.closest(".tabs, table, pre, .logs"))
        .map((e) => `${e.tagName}.${e.className} ${e.scrollWidth}`),
    );
    expect(wide, p).toEqual([]);
  }
  await page.goto(`${url()}/#/today`);
  await page.getByRole("button", { name: "Chat" }).click();
  const chat = page.getByRole("complementary", { name: "Chat" });
  await expect(chat.getByPlaceholder(/^Ask, or describe/)).toBeInViewport();
  expect((await chat.boundingBox())!.height).toBeGreaterThan(700);
  await page.getByRole("button", { name: "Chat", exact: true }).first().click();
  await expect(chat).toBeHidden();
});
