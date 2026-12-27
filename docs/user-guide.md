# Agentline user guide

Agentline runs **pipelines**: a series of steps that AI does for you, with a stop where you
approve the result. For example, "summarize this text, then let me approve the summary", or
"turn this ticket into a code change, open a pull request, and wait for my OK before
deploying".

This guide covers the Mac app, and the same screens in a web browser. Once Agentline is running
you don't need a terminal, code or config files for everyday use, and the Mac app installs
without one.

- [1. Install](#1-install)
- [2. Connect an AI provider](#2-connect-an-ai-provider)
- [3. Run the starter pipeline](#3-run-the-starter-pipeline)
- [4. See what needs you](#4-see-what-needs-you)
- [5. Approve](#5-approve)
- [6. Read the result](#6-read-the-result)
- [7. Compare two runs](#7-compare-two-runs)
- [8. "Needs setup": what it means and how to fix it](#8-needs-setup-what-it-means-and-how-to-fix-it)
- [9. Make more pipelines](#9-make-more-pipelines)
- [10. Read pages, save files, send email](#10-read-pages-save-files-send-email)
- [11. Run a pipeline on a schedule](#11-run-a-pipeline-on-a-schedule)
- [12. Run a whole list](#12-run-a-whole-list)
- [13. Problems, Logs and the rest of More](#13-problems-logs-and-the-rest-of-more)
- [14. Costs and the background AI budget](#14-costs-and-the-background-ai-budget)
- [15. Get help and send a report](#15-get-help-and-send-a-report)
- [16. Your data](#16-your-data)

## 1. Install

Agentline for Mac is a free download, but it isn't signed by Apple yet (that needs an Apple
Developer account, which the project doesn't have). macOS asks you once to confirm you want to
open it.

### Option A: download the Mac app

You need a Mac with Apple silicon (M1 or later) and macOS 15 (Sequoia) or later.

1. Go to the [latest release](https://github.com/huulam29/AgentLine/releases/latest) and
   download **Agentline-1.0.0-mac.zip**.
2. Open the downloaded file. Drag **Agentline** into your **Applications** folder.
3. Open Agentline. macOS says it can't check the app for malicious software. Choose **Done**.
4. Open **System Settings > Privacy & Security**, scroll down to the message about Agentline and
   choose **Open Anyway**, then confirm with your password or Touch ID.

You only do steps 3 and 4 once. Only open a copy you downloaded from the release page above.

**With Homebrew:** if you use [Homebrew](https://brew.sh), this one Terminal command does steps
1 and 2:

```bash
brew install --cask huulam29/agentline/agentline
```

Then do steps 3 and 4 the first time you open it. `brew upgrade --cask agentline` updates it.
`brew uninstall --cask agentline` removes the app and keeps your pipelines and settings.

### Option B: build the Mac app yourself

For an Intel Mac, or if you'd rather build it. You need macOS 15 or later, with Xcode (from the
App Store), [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) installed.

1. Get the agentline source code (for example `git clone` the repository) and open Terminal in
   its folder.
2. Run:

   ```bash
   macos/scripts/build_app.sh --backend --install
   ```

   This takes a few minutes. It builds **Agentline** and copies it into your Applications
   folder (or `~/Applications` if you can't write to Applications). An app you build yourself
   opens without the steps above.

The app opens one window, **Agentline Studio**. Agentline also shows an icon in the menu bar.
Closing the window keeps Agentline running there, so approvals can still reach you. To stop it,
choose **Quit agentline** from that icon (or press ⌘Q).

When macOS asks whether Agentline may send notifications, choose **Allow**. Notifications tell
you when a run is waiting for your approval, and you can approve straight from them.

### Option C: use it in a web browser

The same screens run in any browser, on a Mac, Linux or Windows computer. You need Python 3.11
or later. Download **agentline-1.0.0-py3-none-any.whl** from the
[latest release](https://github.com/huulam29/AgentLine/releases/latest), then in a terminal, in
the folder you downloaded it to:

```bash
python3 -m pip install "agentline-1.0.0-py3-none-any.whl[server]"
agentline serve
```

`serve` prints an address ending in `#token=…`. Open that address in your browser; it signs you in. Each
start makes a new one, so an older tab asks you to sign in. In versions after 1.0.0,
`agentline serve --open` opens the page for you. If another program uses the port, choose another one:
`agentline serve --port 8081`. Keep the Terminal window open while you use Agentline; press Ctrl+C there to stop it. A few
things only the Mac app does: the menu bar icon, the Dock badge and Finder windows.

## 2. Connect an AI provider

The first time you open the app, it asks you to **Connect an AI provider**. You need one. Pick
whichever you have:

| Choice | What you need |
|---|---|
| **OpenRouter** | A key from openrouter.ai. One key gives you many models, and some are free. |
| **Anthropic API** | A key from platform.claude.com (Claude models, paid per use). |
| **OpenAI** | A key from platform.openai.com (GPT models, paid per use). |
| **Claude subscription** | Your Claude Pro or Max login. It needs the Claude Code program on this Mac. |
| **Local server** | Ollama (or a similar program) running on this Mac. No key, no cost, slower. For long texts, make the context length larger in Ollama's settings. |

Steps:

1. Pick a provider.
2. For a key, follow the three lines in the window: open the provider's page, make a key, paste it. For the
   others, sign in or check the local server.
3. Choose **Connect**. You see **You're connected**. If the provider has no model Agentline knows, tick the
   ones you want first.

Keys stay on this Mac and are never shown again. To add another provider or more models later,
go to **Settings > Models > Add models**.

> Tip: the starter pipeline runs on Agentline's built-in AI tool, which needs an API key
> (OpenRouter, Anthropic, OpenAI) or a local server. A Claude subscription on its own works for
> the Chat, but may leave the starter showing **Needs setup**. See section 8.

## 3. Run the starter pipeline

The app comes with one pipeline, **summarize-and-approve**: you paste some text, AI writes a
short summary, and you approve it.

1. On **You're connected**, choose **Try the starter pipeline**. If you closed that window, go
   to **Pipelines** and choose **Run** on the summarize-and-approve card.
2. **Start a run** opens. In **Text to summarize**, paste any text: an email, meeting notes, an
   article. No text at hand? Choose **Fill in an example**.
3. Choose **Start** (or press ⌘Return).

The app goes to **Runs** and shows the run. Each step shows its status as it goes: the
summarize step runs, then the run stops at the approval step.

### Use a file instead of pasting

Any large text box in **Start a run** takes files: choose **Add a file**, or drop one or more
files on the box. Their text appears in the box, so you can check it and remove what the AI
shouldn't see. Below the box you see each file's name and how many words were read. Several
files go in one after the other, each under its name.

- It reads Word (`.docx`), Excel (`.xlsx`, up to 5 sheets), PowerPoint (`.pptx`, with the speaker
  notes), OpenDocument (`.odt`, `.ods`, `.odp`), RTF, PDF, text, Markdown, CSV, JSON, web pages
  (`.html`) and saved emails (`.eml`), up to 10 MB each.
- **A photo or screenshot** works too, and you can paste one. Your AI provider reads it and its text goes into the box:
  check names and numbers. If no AI that sees pictures is found, choose one in **Settings > Chat apps**, under **Images**.
- It can't read older Office files (`.doc`, `.xls`, `.ppt`). A scanned PDF is made of pictures
  too: if you can't select its text, type or paste what you need. Check tables from a PDF, since
  their columns can run together.
- The file is read on your own computer (or your server) and isn't stored. The text in the box
  is saved with the run and goes to your AI provider, like text you type.

## 4. See what needs you

**Today** is the first page once something has run. From the top:

- what is waiting for you: approvals, runs that stopped with a question, problems to fix;
- runs in progress, and the ones that finished lately;
- your pipelines, with a **Run** button for each, and the next scheduled runs.

It keeps itself up to date. Choose a run to open it.

## 5. Approve

A run that reaches an **approval step** waits for you. Nothing after that step happens until
you decide.

- Go to **Approvals** in the top bar, or open the run: what you approve is the first thing on its
  page. The number next to Approvals is how many runs are waiting.
- Each card shows the pipeline, the step it stopped at and what to check: here, the summary's
  title and text.
- Optionally add a **Comment**, then choose **Approve**, **Ask for changes** or **Reject**.

### Edit

When only a word or a number is wrong, open the run, choose **Edit** above the buttons, correct it, then
choose **Approve with my edits**. The next steps use your version. The result says who edited it, and keeps
what the AI had written. You can edit what AI steps wrote, not what was read from a page or a file.

If you make the same kind of correction every time, choose **Teach this step** under the result. The AI compares
the two versions and suggests one rule. Read it, change it if you like, then choose **Add to the
instructions**. It counts from the next run on.

### Ask for changes

When a result is nearly right, write what should be different ("shorter, and mention Friday") and
choose **Ask for changes**. A new run starts with the same input, and the AI changes its last
result as you asked. If your pipeline asks for approval, it asks you again. On a finished run, the
same button is under the result.

- The earlier run stays as it is, and **Compare** shows the two side by side.
- Steps before the one that wrote the result keep what they had, so changes come faster and cost less. For newer facts,
  tick **Do the earlier steps again too**.
- Steps that save or send run again, and approvals ask again. The page says which steps do.
- You can ask as often as you like; the AI also sees what you said before.
- It works with every pipeline that has an AI step. It isn't offered on the runs of a list.

### Reject

Reject is a normal answer, not a failure: the run stops there and shows **Rejected**, with who
rejected it and your comment. It doesn't open a Problem or start any AI work. If you change your
mind, **Try again with this feedback** on the rejected run starts a new one with your words, from
the first step.

You can decide where an instruction puts your words by naming them in an optional block, which a
first run leaves out:

```text
{{#payload.feedback?}}
## What to change this time
{{payload.feedback}}
{{/payload.feedback?}}
```

You can also approve from the run itself (**Waiting for your approval** on the run page) or
from the notification.

## 6. Read the result

Open **Runs** and pick the run. Runs are named after what they are about; if there are many,
search for a word from the name, the input or the result. The **...** button on a run renames
it, pins it to the top or archives it (archiving hides a run, it doesn't delete it;
see [Your data](#16-your-data) for deleting one).

When it has finished, the **Result** section shows what it produced, laid out for reading; lists
of things, such as tasks with an owner and a date, show as a table.

- **Copy** copies everything as plain text. Longer parts, such as an email, have their own
  **Copy**.
- **Save** offers a Word document, plain text and Markdown, and an Excel file when the result has tables. It
  opens in Numbers and Google Sheets too.

- **Save > New email** opens your own mail app with the text filled in. Nothing is sent until you send it.
- **Print or save as PDF** prints the result alone, on white. (In the Mac app, save a Word document
  instead.)

The rest of the page, from the top:

- While a run works, you read which step it is at, what that step does and for how long it has
  worked.
- If a run failed, you read what went wrong. **Fix with Chat** asks the Chat to find the cause and
  suggest a fix; **Try this step again** goes on from that step.
- **Steps** lists every step with its status, time and cost. Choose a step to see what it made.
  **Graph** shows the same as a diagram; Agentline remembers which one you prefer.
- **Details: time, cost and report** has the numbers. **Report** gives a summary of the whole run
  that you can download or share. Secrets are removed from it.

### Say it once: About you and your work

If you keep asking for the same change, tick **Remember this for every pipeline** when you ask. It goes into **About you
and your work** in **Settings > General**: a short text that every AI step reads, such as who you are, how you like things
written, and facts that keep coming back. It is sent to your AI provider, so leave out passwords.

### Go on from a run

- **Run again** opens **Start a run** with the answers you gave last time. Change what you like, then start. It is also
  in the **...** menu of every run.
- **Use in another pipeline** opens it with this result filled in: pick the pipeline, and check the box it went into.

Nothing starts until you choose **Start**.

## 7. Compare two runs

After **Ask for changes** or **Try again**, the top of the page lists the versions: **Version 1**,
**Version 2**, with what you asked for. Choose one to go back to it, or **Compare with version 1** to see
whether the new one is any better. For any two runs, open the **...** menu of a run and choose **Compare with...**, or choose **Select** in
the Runs list, tick two runs and choose **Compare**.

To put several results into one spreadsheet, choose **Select** in the Runs list, tick the runs, then **Save as
table**. When every result has the same kind of table (receipts, for example), their rows are joined into one list.

One sentence says what differs. Below it are both results and both inputs side by side, with the
words only one of them has underlined, then time, cost, AI model and rating. If the pipeline was
changed between the two runs, the page says so and can show what changed.

## 8. "Needs setup": what it means and how to fix it

A pipeline marked **Needs setup** is fine in itself, but this Mac is missing something it needs
to run, for example:

- an **AI tool** it uses isn't added (such as Claude Code, which some templates need);
- a **model** or the key for that model's provider isn't set;
- a key for a connected service (Jira, GitHub, or a tool server) isn't set.
- the pipeline still has a value to fill in: an example from a template (`change-me`), an
  empty value a step needs, a folder that doesn't exist on this computer, or a program a step
  runs that isn't installed.

A pipeline that needs setup can't start yet. Nothing is lost and nothing is half-run.

Every missing item has a button that fixes it right there:

1. Open the pipeline and choose **Needs setup** at the top, or start a run of it: **Start a
   run** shows the same list.
2. Each item says what is missing in plain words, with a button under it:
   - **Connect Jira**, **Connect GitHub**, **Connect OpenAI** and the like open a small form.
     Type the values (for Jira: your site address, like `https://yourteam.atlassian.net`, your
     account email and an API token; **Get one** links to where you make the token). Choose
     **Test connection** to check them before saving, then **Save**. If the test failed, Save reads **Save anyway**. Keys are saved on this
     computer only, never in the pipeline.
   - **Add Claude Code** (or another AI tool) opens the Add an AI tool window.
   - **Install …** and **Sign in to Claude** show the one Terminal command to run, with
     **Copy**; run it, then choose **Check again**.
   - Other items open the right Settings page, or show the step in the editor so you can pick
     another model or AI tool, or type your own value (such as the folder of your project).
3. After each fix the list checks again. When nothing is left it says **Ready**, and you can
   start the run. No restart is needed.

You can also ask the Chat to do it: it fills the values in for you, and asks you to type keys
and tokens yourself on its card.

When something that starts runs by itself (a schedule or a Jira ticket) hits a pipeline that
needs setup, no run starts. Instead one entry appears under **More > Problems**, and its
**Fix this** button takes you to the pipeline.

## 9. Make more pipelines

On **Pipelines**, choose **New pipeline**. Each card says what you give and what you get. Search
to find one, then choose:

- **Try it with an example** to see what it does: it makes the pipeline and opens **Start a run**
  with a sample filled in. Nothing runs until you choose **Start**.
- **Use this** to give it a name and choose **Create**. The pipeline opens in the editor, where
  you can see and change its steps.

The **Everyday** templates need only an AI provider, and each but News digest
stops for your approval. News digest only saves a file, so it can run on a schedule by itself:

| Template | You give | You get |
| --- | --- | --- |
| Summarize and approve | Any text | A short summary with key points and actions |
| Meeting notes | Rough notes | Decisions, tasks with owners and dates, a follow-up email |
| Reply drafter | A message and a few words on what to say | A reply, and what to check before sending |
| Explain a letter | A letter, contract or form, also as a photo | What it says, what to do and by when |
| Translate a text | A text and the language you need | A translation, and the words worth checking |
| Weekly update | Loose notes from your week | A short update with a subject line |
| News digest | Web pages or news feeds, and what you care about | A short digest with links, saved as a file |
| Content review | A draft and who reads it | What to fix, worst first, and an improved version |
| Compare options | Your options and what matters | A side-by-side table and a recommendation |
| Receipts to a table | Receipts or invoices, as photos or files | One table for your spreadsheet, and what to check |
| Feedback themes | Comments, one per line | The themes, how often each comes up, and quotes |

These templates send nothing to anyone: a reply or an email is text to copy. AI can make mistakes, so check
names, dates and numbers before you approve. The counts in Feedback themes are the AI's own.

The templates **For software teams** say what else they need, for example "Needs Claude Code,
GitHub and Jira".

The **Steps** tab lists the pipeline's steps in order, in plain words:

- Choose a step to change it on the right.
- **Add a step** between two steps offers to ask AI, wait for approval, read a web page, save a
  file, send an email or use another app. An AI step already reads what the step before it made; you
  write what to do with it.
- The arrows move a step, and × removes it. An arrow that can't be used says why when you point
  at it, for example "Approve uses what Summarize makes".
- **Save** keeps your changes, then **Run** starts a run.

Choose an AI step to write what it does:

- **Instructions** is plain text. **Put in a value** lists the run's input and what earlier steps
  made; choosing one puts it where the cursor is.
- **Output fields** are the named parts of the answer, for example a title and a list of key
  points. Later steps can use each one. With no fields, the answer is plain text.
- **Try this step** runs only that step, with the values of an earlier run or your own, and shows
  the answer next to the instructions. Change the text and try again until it's right, then save.
  Each try is one real call to your AI model. Steps that work in a code repository need a run.

The **Graph** tab shows the same pipeline as a diagram. Use it for decisions, loops and steps
that run at the same time.

The **Team** template is a small software team for one repository: a manager turns your task
list into briefs and a checklist for each task, two developers build the tasks at the same time
(each on its own branch), and QA checks every task against its checklist and its developer's
report. When QA sends tasks back, only those are redone, at most twice. It needs Claude Code
and a repository in `agentline.toml` (`[repos.<name>]` with `remote` and `default_branch`);
"Needs setup" says so if it's missing. Nothing is pushed: the branches stay in agentline's copy.

To change a pipeline, open the **Chat** (the Chat button at the far right of the top bar, or
⌘J) and say what you want in plain words, for example "add a step that translates the summary
into French". The Chat shows the change as a card for you to accept.

You can also give the Chat a document: drop a Word file, PDF, spreadsheet or email on its box, or use the
paper clip, and ask about it, or ask it to run a pipeline on it (several files: one run for each). What you attach goes to the AI provider the Chat uses.

### Start from scratch

If no template fits, choose **New pipeline**, then **Start from scratch**. One screen asks for a name,
what the AI should do, what you'll give it each time, whether it stops for your approval, and what
happens then: nothing more, save a file or send an email. **Create** makes the pipeline, ready to run.

### Change what a run asks for

Open the pipeline and choose **Edit questions** under **When it runs**. Add, change, move or remove
questions; beside them you see the form as it will look. A new answer is added to the AI's
instructions for you. A question whose answer a step still uses can't be removed: you are told which
step.

### Names, copies and undo

- The **...** button on a pipeline's card renames it or makes a copy. A copy never starts by itself,
  even if the original runs on a schedule.
- To rename a step, choose it and type a new name at the top of the panel. The copy button on a step
  puts a copy right after it.
- **Undo** and **Redo** are at the top of the editor, or press Cmd+Z and Shift+Cmd+Z (Ctrl on Windows).
- Dry run, history, export and delete are under **More**.

### Delete a pipeline, and get it back

Open the pipeline and choose **More > Delete**. It goes to **Recently deleted** at the end of the
**Pipelines** page, with its steps and instructions. **Restore** puts it back; if it ran on a schedule or
watched a folder, it does so again from then on. Its runs stay in **Runs** either way. Nothing leaves
that list until you choose **Delete for good**.

## 10. Read pages, save files, send email

**Add a step** in the editor offers three everyday steps besides asking the AI:

- **Read a web page** gets the text of a public page, PDF or news feed (RSS) for the next step. Put one
  address per line to read several. Pages that need a sign-in, or that build their text with
  JavaScript, can't be read this way.
- **Save a file** keeps a result on this computer. The name's ending picks the kind: `.md` or
  `.txt` for a document, `.xlsx` for a table in Excel, Numbers or Google Sheets. With no folder, files go
  to the `files` folder in Agentline's data folder. A file that's already there is kept: the new one
  gets `-2` in its name, unless you choose otherwise.
- **Send an email** sends from your own account. With **Attach as a file**, a step's result goes along as
  a file, for example a table as an Excel file. The first time, **Needs setup** asks for your
  address and an *app password*, which your mail provider gives you in its security settings (it
  isn't the password you sign in with). Put a **Wait for approval** step before it to read every
  email before it goes out. If Agentline is stopped at the very moment it sends, it asks you
  instead of risking a second copy.

A web page can contain text written to mislead an AI. Before a step that acts on what a page said
(an email, a comment), keep an approval step.

## 11. Run a pipeline on a schedule

1. On **Pipelines**, choose **Run on a schedule** on the pipeline's card.
2. Pick how often and at what time. The sentence and the next three dates show what you picked.
3. Fill in what each run works on. Every scheduled run gets the same input. Don't put passwords
   or keys there: Agentline refuses what looks like one.
4. Choose **Save schedule**.

Runs start only while Agentline is open and the computer is awake. If it was closed at a planned
time, one run starts when it opens again; **Advanced** has the other choices. **More > Scheduled**
lists everything that runs by itself. **Pause** stops a schedule for a while, and times that pass
meanwhile don't run later. **Turn off** removes it.

A pipeline has one way to start by itself: if yours starts from GitHub or Jira, a schedule
replaces that, and Agentline asks first.

### Start on new files

A pipeline can also start for each file you put in a folder, for example every offer you save in
**Documents > Offers**.

1. In **More > Scheduled**, choose **Watch a folder**. Pick the pipeline and the folder.
2. If the pipeline asks for more than one text, say which one gets the file's text. The other
   answers are the same for every file.
3. Choose **Save**, and put a file in the folder. Its run starts within about ten seconds.

Files that were already in the folder are left alone, and so are folders inside it. Each file
starts one run, also when you edit it later. Agentline never changes or removes a file. If it was
closed when files arrived, they start when it opens. Three runs work at a time; the other files
wait their turn.

**More > Scheduled** lists files that couldn't be read, with the reason. After five failed runs in a
row no more start until you choose **Resume**. While it is paused, files that arrive are left alone.
A pipeline someone sends you starts paused when it watches a folder.

## 12. Run a whole list

To do the same for many things, for example a reply to each of 30 messages, choose **Run it for a whole
list** in **Start a run**, or **More**, then **Lists**, then **Run a list**.

1. Choose the pipeline, and paste your rows or add an Excel or CSV file. Cells copied from a
   spreadsheet work, and so does one text per line. Leave an empty line between longer texts.
   To do the same for many files, for example a summary of each letter, add them all at once, or drop
   the folder they are in: every file becomes one run. Word, PowerPoint, PDF, text, email and photos work, and your AI provider
   reads the photos. Files you added in **Start a run** can go the same way: choose **Run it once
   for each file** under the box. A file that is empty, or longer than 50,000 characters, is named and left out.
2. Under **What each run gets**, check which column answers which question. A question without a
   column gets the same answer in every row.
3. Rows that can't run are listed with the reason, for example an empty answer. Fix them, or start
   without them.
4. Choose **Start**. Three runs go at a time unless you choose another number. A list has at most 200
   rows.

The list's page shows how far it is, and a line for each row. When answers wait for your approval,
**Go through them** opens the first; after you decide, **Next one waiting** leads to the next. You
decide on each one yourself.

- **Pause** starts nothing more until you choose **Go on**. **Stop the list** can't be undone. Runs
  that have started finish either way.
- A list pauses by itself when five runs in a row fail, the month's budget is used up, or the
  pipeline needs setup. Its page says why.
- **Try the failed again** repeats only the rows that failed.
- **Run again** opens the same rows and answers once more, for example after you changed the pipeline's
  instructions. You can change them before you start.
- **Use the results in another pipeline** puts every finished result into one text and opens **Start a
  run** with it. Use it to get one answer from all of them, for example an overview of 20
  letters with the template **One overview from many texts**.
- **Save** gives an Excel file with your rows, what became of each, and the results. Or it makes Word files of
  the finished results: one document with a page for each, to print or read, or a file for each, to send.

In Runs, Today, Approvals and notifications a list is one entry, however many rows it has. To see its
runs in Runs, search for them or use the filter.

## 13. Problems, Logs and the rest of More

The top bar has **Today**, **Pipelines**, **Runs**, **Approvals** and **Settings**. Everything else is under
**More**. A number on More means something under it needs you.

| Page | What it is for |
|---|---|
| **Problems** | Things to fix in your pipelines: missing setup, failed runs. A failure that repeats is one row; setting it to Fixed closes every repeat. **Fix this** helps with each one. |
| **Lessons** | What reviews of finished runs learned about each pipeline. |
| **Insights** | Trends of finished runs: time, cost, failures, ratings. |
| **Costs** | What the AI cost, and a monthly budget. |
| **Logs** | The app's activity, for troubleshooting. The view stays still while you read; scrolling up stops it following, and new lines show as "N new lines". |
| **App reports** | Crash and error reports about Agentline itself. |

You can also press ⌘K to jump to any page by name.

## 14. Costs and the background AI budget

AI providers charge per use (a local server is free). Agentline records what each run cost.

- **On a run:** the run page shows its cost next to its status, and **Steps** shows the cost of
  each step. A pipeline can have its own limit per run: the starter stops at $0.50.
- **More > Costs** shows the spend over the last 7, 30 or 90 days, and this month. Set a
  **Monthly budget (USD)** there to see how much of it you have used.

Some AI work can happen in the background, without you starting it. It can look
into each failed run and say what went wrong, and it can review finished runs for
lessons. Both are off unless you turn them on, so no AI money is spent that you didn't ask
for. (A failure caused by a missing setting is still explained at once, for free, without AI.)
You control both in **Settings > General > Background AI**:

- **Daily budget (USD)** is the most background AI may spend per day. When it is used up, further
  background jobs are skipped until the next day (UTC), and each one says why where its result
  would appear. A job stopped before its AI answered (each gets 3 minutes) still counts, at an
  estimate marked as such, because the provider may charge for it.
  Set it to 0 to turn paid background AI off.
- **Look into every failure** and **Review runs by itself** turn each one on.
- **Recent jobs** lists what ran, with **Cancel** for a job that is waiting or running.

Work you ask for yourself, such as **Find the cause** or a review you click, or a Chat reply, never counts
against the daily budget.

## 15. Get help and send a report

- **Ask the Chat.** It knows your pipelines and settings, and it can explain an error or make a
  change for you.
- **When a run failed:** open it and choose **Fix with Chat**, or use **Report** to share what
  happened.
- **When the app misbehaves:** go to **More > App reports** and choose **Export reports…**. It
  saves one `.zip` with the reports, basic system information (app version, macOS version) and
  the last part of the log, with keys and tokens removed. Attach that file to your message to
  whoever supports you. Nothing is sent anywhere unless you send it.
- **Which version you have:** **Settings > General**, or **agentline > About agentline** in the
  menu bar of the Mac app.

If the app quit unexpectedly, the next time you open it a banner says so, with **View report**.

## 16. Your data

Everything stays on your Mac:

- Your pipelines are in **Documents > agentline > pipelines**. You can pick another folder in
  **Settings > General**.
- Run history, settings, keys and reports are in Agentline's data folder,
  `~/Library/Application Support/agentline`. **Settings > General** shows where it is.
- Keys are stored in a file only your user account can read. They never go into the pipeline
  files or into reports.
- Run history is kept in a SQLite database in the data folder. (Postgres is experimental:
  it is tested automatically but nobody runs it daily. SQLite is the supported store.)

### Delete a run for good

If you pasted something into a run that shouldn't be kept, open the run's **...** menu and choose
**Delete for good**. To delete several, choose **Select** above the Runs list. It works on runs that have
ended, and it can't be undone.

- **Removed**: what you gave the run, its results, notes, messages and ratings, its Problem if it had one,
  and its row's data if it came from a list.
- **Kept**: that a run took place, who approved it and what it cost, so your totals stay right.
- **Not covered**: files the run saved, email it sent, Chat conversations, and backups. Before an update
  changes the database, Agentline also saves a copy named `agentline.db.v...-backup-...` in the data
  folder. Delete old backups yourself if they must not have it either.

### Back up and restore

**Settings > General > Back up now** saves one .zip file. It has your run history, settings,
people, chat app links, Chat conversations, artifacts, pipelines and lessons. Your API keys are
not in it, so you can keep the file anywhere. You can take a backup while runs are going.

**Back up every day…**, below it, does this by itself once a day while Agentline is open, and keeps the last
7. Choose a folder that also lives somewhere else, such as iCloud Drive, Dropbox or a second disk. If no
backup could be saved for two days, **Today** says so.

To put a backup back, go to **Settings > General > Restore from backup…** and choose the .zip.
A window says what happens before anything changes; choose **Restore and restart** to go ahead.

- Everything in the data folder is replaced by the backup: run history, settings, people, chat
  links, Chat conversations, artifacts, and pipelines kept in the data folder.
- Your current data isn't deleted. It's kept as a safety copy next to the data folder, named
  `agentline.before-restore-<date>`.
- Your current API keys are kept (a backup has none, unless it was made with the command
  line's `--include-secrets`).
- Agentline checks the file first and refuses anything that isn't a backup it made. Then the
  engine restarts, restores the backup before it opens any data, and the page reloads with a
  message saying it worked. If the restore fails, nothing is changed and the message says why.
- Pipelines kept outside the data folder (such as Documents > agentline > pipelines) come back
  in a `restored-external` folder inside the data folder; copy them back yourself if you want
  them.
- Restore works only on the computer Agentline runs on. In the Mac app, quit and reopen
  Agentline after a restore if anything looks out of date.

You can also ask the Chat to restore a backup: it shows a card where you choose the file.

**Settings > General > Space used** shows how much room your data takes and what takes it.

To remove Agentline, quit it and drag it from Applications to the Trash. Your pipelines stay in
Documents. To remove the run history, settings and keys as well, delete the folder
`~/Library/Application Support/agentline`.
