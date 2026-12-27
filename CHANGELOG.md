# Changelog

All notable changes to agentline are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/) (the Python package spells release candidates like `1.0.0rc3`).

## [Unreleased]

### Added

- **Many files at once.** In Run a list, drop several Word files, PDFs or photos, or a folder, and the pipeline runs once for each.
- **A list's results as Word files**: one document with a page for each, or a file for each.
- **Run a list again**, with the same rows and answers, ready to change.
- **Documents in the Chat.** Attach or drop a Word file, PDF, spreadsheet or email and ask about it.
- **One answer from a whole list.** A list's page has **Use the results in another pipeline**, which hands on all finished
  results as one text. The new template **One overview from many texts** says what they say together, where they differ
  and which text each point comes from.
- **Three new templates**: Explain a letter, Translate a text, and Receipts to a table. All three take photos.
- **Versions.** When you ask for changes, the page lists Version 1, 2, 3 with what you asked for. Go back to an earlier
  one with a click, or compare two.
- **Several runs in one spreadsheet.** In Runs, choose **Select**, tick the runs, then **Save as table**. Receipts of ten
  runs become one list.
- **New email** in a result's **Save** menu opens your own mail app with the text filled in.
- **PowerPoint, OpenDocument and RTF files** can be added in Start a run, like Word and PDF files. A list can start from
  an OpenDocument spreadsheet.
- **A backup every day** (Settings > General > Backup), into a folder you choose. The last 7 are kept.
- **Send an email** can attach a step's result as a file, for example a table as an Excel file.
- **Real Excel files.** Tables are saved as .xlsx, with numbers and dates you can add up and sort. Before, Excel put
  every row into one cell in countries that use a decimal comma. The step **Save a file** writes .xlsx too.
- Spreadsheet columns are in the order the step gives them, not in alphabetical order.
- **Teach a step from your correction.** After you edit a draft and approve it, **Teach this step** suggests one rule
  from your edit. Read it, change it, and add it to the step's instructions, so the next run gets it right.
- **At an approval, the whole text is there to read**, without "Show all". Dates and amounts in tables stay on one line.
- **Ask for changes is faster and costs less**: the steps before the one that wrote the result keep what they had. Tick
  "Do the earlier steps again too" for newer facts.
- **Pictures**: drop or paste a photo or screenshot on a text box of Start a run, and the AI writes its text into the
  box for you to check.
- **About you and your work** (Settings > General): write once who you are and how you like things written, and every
  AI step reads it. Ask for changes can add a line to it ("Remember this for every pipeline").
- **Run again** starts a run with an earlier run's answers, ready to change.
- **How long and how much, before you start**: Start a run says what the pipeline usually takes, and the run page says it
  for the step that works.
- **Use in another pipeline** hands a finished result to the pipeline you pick, without copy and paste.
- **The same problem shows once** in Problems, with how often it happened and a link to each run. Setting it to
  Fixed closes all of them.
- **Setup help for Ollama**: where to get it, how to get a model, and what is missing when it doesn't work. Slow
  models on your own computer get ten minutes to answer instead of one.
- **A text too long for a model on your computer is noticed.** Ollama can drop part of a long text without
  saying so; the step now stops and says how to fix it.
- **A schedule that keeps failing says so** on its card and under Scheduled ("The last 12 runs failed").
- **Signing in to Claude is easier**: copy the command with one click, and the app notices when you come back signed in.
- **Search your pipelines** by name or description, once you have more than nine.
- **Help with your first API key.** The setup window says where to make a key and what it costs, notices a
  key from another provider, and goes straight on once it works, without choosing among hundreds of models.
- **`agentline serve --open`** opens the page in your browser, already signed in.
- **AI provider errors in plain words**: no credit left, a refused key, too many requests, a text too long for the
  model. The run shows what to do, with a link to the right page.
- **Space used.** Settings > General shows how much room your runs, files and backups take.
- **Delete a run for good.** From a run's menu, or several at once: what you gave it, its results and
  everything written about it are removed. Its cost still counts.
- **Edit before approving.** Correct a word or a number in what the AI wrote, then choose "Approve with my
  edits". The next steps use your version, and the AI's version is kept.
- **Ask for changes.** On a finished result, or instead of approving, say what should be different
  ("shorter, and mention Friday"). The AI changes its last result in a new run. It works with the
  pipelines you already have.
- **Recently deleted.** A deleted pipeline goes to a list at the end of **Pipelines**, where you can restore
  it with its steps and instructions, or delete it for good.
- **Start on new files.** Choose a folder for a pipeline (**More > Scheduled > Watch a folder**), and each
  file you put in it starts a run with the file's text. Files already there are left alone, files that
  can't be read are listed with the reason, and it stops by itself after five failed runs in a row.
- **PDF files:** add a PDF in Start a run and its text appears in the box, like a Word file. **Read a web
  page** opens links to PDFs too. Scanned pages have no text to read, and the app says so.
- **Run a whole list:** one pipeline for every row of a spreadsheet or pasted text, up to 200 rows, a
  few at a time. Bad rows are named before anything starts, answers that wait lead from one to the
  next, and the results come back as a spreadsheet. A list pauses itself when many runs in a row fail
  or the budget is used up. Also in the Chat and as `agentline lists`.
- **Start from scratch:** say in your own words what the AI should do, what you'll give it and what
  happens with the result, and get a pipeline that is ready to run.
- **Edit questions:** change what a run asks for in a list, with the form beside it. The AI's
  instructions learn about new answers.
- **Rename** pipelines and steps in any language, **copy** a pipeline or a step, and **undo and redo**
  in the editor.
- **The result comes first.** A run's page now opens on what you need: the result of a finished run,
  what to approve, what went wrong, or which step is working and for how long. The steps are a plain
  list below, with the graph one click away. It reads the same on a phone.
- **Compare two runs** side by side: one sentence on what differs, the changed words underlined, time,
  cost, model and rating, and what changed in the pipeline between them.
- **Print or save as PDF** for a result.
- **Today, a first page that says what needs you**: approvals, stopped runs and problems on top, then
  what is in progress, what finished lately, what is planned next, and your pipelines to run.
- **Edit a pipeline as a list of steps.** The editor opens simple pipelines on a new **Steps** tab:
  a numbered list in plain words, where you add a step between two others, move or remove one.
  A new AI step already reads what the step before it made. The graph is one click away.
- **Write a step's instructions in the app.** The editor shows the text itself, also when it's kept
  in a file next to the pipeline. **Put in a value** lists what earlier steps made, so you pick
  "Summarize: Key points" instead of typing `{{summary.key_points}}`.
- **Try one step.** **Try this step** runs a single AI step on the values of an earlier run (or
  your own) and shows the answer beside its instructions, before you save anything.
- **Everyday steps: Read a web page, Save a file, Send an email.** Add them from **Add a step**.
  Pages and news feeds become text for the next step; results are saved as documents or as a
  table that opens in Excel; email goes out from your own account (Gmail, iCloud, Yahoo and
  others need only your address and an app password).
- **Actions as forms.** An action step asks for "To", "Subject" and "Message" instead of names and
  values.
- **Output fields as a list**: a name, a kind and what goes there. JSON is still one click away.
- **History includes a step's instructions**, and restoring a version brings them back too.
- **Run from the editor.** A **Run** button starts the pipeline you're looking at.
- **Help inside the app.** The `?` in the top bar opens the guide at the part about the page you're
  on. You can search it, and it works offline. Press `?` anywhere to see the keyboard shortcuts.
- **Runs have names you recognize.** A run is called what it is about ("Q4 travel budget")
  instead of a number and a code: the title of its result, or the first line of what you
  gave it. You see the same name in Runs, Approvals and Pipelines, and you can rename any run.
- **Search and filter runs.** Search by name, input or result text (press `/`), filter by status
  or pipeline, and page back through all your runs, not only the latest 500. Runs are grouped by day.
- **Tidy up runs.** Pin the ones you need to the top and archive the ones you're done with, one
  or several at a time. Archiving deletes nothing: choose **Archived** to see them or bring
  them back. The Chat can do all of this too, and so can `agentline runs list --search`,
  `runs rename`, `runs archive` and `runs unarchive`.
- **Run a pipeline on a schedule.** Open "Run on a schedule" on a pipeline's card, in the editor or
  from the command palette, and pick every day, weekdays, certain days, monthly or every few
  hours. You see the schedule as a sentence with the next three dates, and you fill in what each
  run works on, just like Start a run. Agentline must be open for the runs to start.
- **Scheduled page** (under More): what runs next, how the last scheduled run went, and which
  pipelines still need setup. Pipeline cards show the next time too.
- **Pause and resume a schedule.** Times that pass while it is paused don't run later.
- The Chat can set, change, pause, resume and turn off a schedule.
- **Everyday templates.** Six new pipelines that need only an AI provider: meeting notes, reply
  drafter, weekly update, content review, compare options and feedback themes. Each stops for
  your approval, and a rejected run can try again with your feedback.
- **News digest template.** Name a few web pages or news feeds and what you care about, and get a
  short digest with links, saved as a file. Put it on a schedule to have one every morning.
- **Results show what was saved or sent.** A pipeline that ends by saving a file or sending an email
  shows the text itself, with "Saved as ..." and a link to its folder.
- The Chat can try one step of a pipeline and show the answer.
- **An easier template gallery.** Templates are grouped into Everyday and For software teams,
  with a search box and what you give and get on each card. **Try it with an example** opens
  Start a run with a sample filled in. The Chat can create a pipeline from a template too.
- **Files in Start a run.** Drop or choose Word, Excel, text, CSV, JSON, web page and email files
  on a large text box; their text appears in the box to check and edit. Files aren't stored.
- **Start forms in plain words.** A pipeline can describe its start form (`start.fields`): labels,
  help, choices, required answers and an example.
- **Tables in results.** Lists such as tasks with an owner and a date show as a table, and so do
  Markdown tables. **Save** offers a Word document, plain text, Markdown, and each table for Excel
  or Google Sheets; longer texts have their own **Copy**.
- **Install with Homebrew.** `brew install --cask huulam29/agentline/agentline` installs the Mac
  app, and `brew upgrade --cask agentline` updates it. It's the same unsigned app, so macOS still
  asks you once to allow it.

### Fixed

- On Windows, settings, people and feedback with accented letters are read correctly.
- Two quick saves of a pipeline, the settings or a key both take effect at once.
- The Chat's answer in a run no longer waits behind background AI jobs that were only queued.
- Notifications name the run and say what happened in plain words: "Finished: Travel budget", not "Run done: summarize-and-approve".
- Run a list, already open, takes the files the Chat hands to it.
- A long conversation with files in the Chat no longer becomes too much for the AI model.
- A step added in the editor gets a blank line before it in the YAML, in files that have one between steps.
- A finished run's page shows its automatic name within a few seconds.
- **Long messages to the Chat** were cut after 20,000 characters without a word. The limit is 60,000 now, and the Chat is
  told when something is missing.
- On a phone, the **Chat** fills the page (it was too small to see), and **Settings > General** and **Insights** fit its
  width.
- **Problems** opens the first problem at once, with **Find the cause** next to it. The word "triage" is gone from the
  app.
- The Lessons page no longer says that runs are reviewed by themselves when that is turned off.
- An action that finished in the moment its step ran out of time is recorded, so it isn't done a second time. The same
  goes for background AI jobs that finish while the engine stops: their result is kept and not paid for again.
- A failed run could show its background check as "queued" for good when the app was closed at the wrong moment.
- When an AI provider says "too many requests", has trouble or can't be reached, the tries of a step are spaced over
  20 to 60 seconds or as long as the provider asks. They were used up within 3 seconds. Meanwhile the run says why and shows a neutral "Retrying", not a red cross. A list starts no new rows in that time.
- When the computer went to sleep during a step, the step could run, and be paid for, a second time on waking.
- `agentline serve` on a port that another program uses says so and names a free one; when Agentline is already
  running it says where.
- An AI answer that was cut off at its length limit is asked for again with twice the room, instead of failing with a
  message about a schema. A plain text that was cut is marked as incomplete.
- A pipeline open in two tabs: the YAML tab no longer overwrites a newer version without asking, and you can choose
  to keep your own changes.
- Setup said you were connected when Claude Code was installed but signed out, and the first run failed.
- **Agentline stays quick with hundreds of failed runs.** The Problems list could take minutes and slow every page.
- Escape no longer throws away what you typed in a window without asking, and works in every window. The Tab key
  stays inside the open window.
- The first message to the Chat no longer holds up every other page while it loads.
- With no AI connected, the Chat says so and offers to connect one, instead of naming Claude Code and failing.
- In long windows the Save and Cancel buttons stay in sight.
- **Connecting an AI provider from Start a run** works: the key you pasted was thrown away and the window closed.
- Background AI work that was just starting when Agentline is quit goes on at the next start.
- A key copied with a space around it is no longer refused.
- Reloading the page in Settings opens the same tab again, and on a phone the open tab is in view.
- **Try again with this feedback** gives the AI the result it was about, not only your words.
- **Today** and **Pipelines** refresh about nine times faster when you have many pipelines.
- Problems and messages in Telegram, Slack and Discord use the names you gave pipelines and steps.
- **Read a web page** gives up in time on a site that answers very slowly.
- A long answer with many spaces, empty lines or unclosed marks no longer freezes the page.
- An Excel file made to fill memory is now cut short, and a list that is too large says which rows were
  read.
- **Read web pages** no longer opens a few unusual addresses that point back to your own network.
- Buttons and links are larger on phones, every page has a heading for screen readers, and the browser
  tab says which page is open.
- Insights, Lessons and Costs show pipelines and steps by the names you gave them.
- A run that starts from a letter or message is no longer named after its greeting ("Hi Anna,").
- The Pipelines page asks the engine once instead of once per pipeline.
- Changing the time of a schedule no longer starts a run for a time earlier that day after a
  restart, and a new schedule whose first time was missed now runs once Agentline opens again.
- **Nested lists.** A list inside a numbered list no longer continues the outer numbers.
- **Start a run on a phone.** Run on a pipeline card opened nothing on a narrow screen.

## [1.0.0] - 2026-12-17

### Added

- **Mac app download.** `Agentline-1.0.0-mac.zip` on the release page, for Apple silicon Macs
  with macOS 15 or later. It isn't signed by Apple yet, so macOS asks you once to allow it
  (System Settings > Privacy & Security > Open Anyway); the user guide has the steps.

### Changed

- **Install from the release page.** The user guide installs the Mac app from the download and
  the browser version with `pip install` of the release's package; building from source is
  still there, for Intel Macs.

### Fixed

- **No build-machine paths in the Mac app.** The bundled engine no longer carries the folder it
  was built in, and the build stops if any is left.

## [1.0.0-rc.3] - 2026-12-17

### Added

- **Benchmark on a real project.** `docs/benchmarks/spike-log/`: agentline against Claude Code
  subagents on 5 spike-log features (two rounds, blind-reviewed), then the whole 10-feature
  shortlist shipped as one pull request; summary in the README.
- **Rework only what was sent back.** A step that runs once per item can say which items to
  redo when the pipeline loops back, for example `rerun: review.changes`. Only those run again;
  the others keep their result. In the editor it's under Advanced, as "On rework, redo only".
- **Team template.** A manager briefs your tasks and writes a checklist for each, two developers
  build them in parallel, QA checks each task against its checklist and its developer's report,
  and only what QA sends back is redone. Needs Claude Code and a repository.
- **A step can read its own item's result from an earlier step.** In a step that runs once per
  item, `{{each.build}}` is this item's entry of the earlier step's list.

### Changed

- **"Needs setup" names a missing repository.** A pipeline whose steps work on a copy of a code
  repository now says so before it starts when no repository is set up, instead of failing
  after it starts.

### Fixed

- **The installed package serves the app.** `pip install agentline[server]` then `agentline serve`
  used to show no page, because the built web UI wasn't in the package.

- **A run's status is current while its steps work.** It used to say "Not started" while the
  first step ran, and "Waiting for usage limit" after the limit had reset, until a step finished.
- **A run waiting for a usage limit no longer looks broken.** It shows "Waiting for usage limit"
  and when it carries on by itself, in the app and in `agentline runs list` / `runs show`,
  instead of "Retrying" or "failed". The run's history has a line saying so.
- **A usage limit no longer ends a run.** When Claude Code says you've hit your session or
  weekly limit, the step now waits until the time the limit resets and then carries on,
  without using up its retries. Before, a run could stop within seconds and need a manual retry.
- **Run reviews notice retried tasks.** In a step that runs once per item, each item's own
  retries and any waits for a usage limit now count as signs of trouble.

## [1.0.0-rc.2] - 2026-12-16

The second release candidate: fixes from two rounds of independent review. Still no signed
Mac build (there is no Apple Developer account yet); see the user guide for how to get the app.

### Added

- **Try again with this feedback.** A rejected run's page has a button that starts a new run
  with the same input plus the reason you gave, so the AI step can do better. You can edit the
  feedback first. The rejected run stays as it was. The Chat can do it too, and in chat apps a
  rejection notice has a **Try again** button (or send `/again <run> [what to change]`). Your own
  pipelines can use the feedback in a prompt with `{{payload.feedback}}`; see the user guide.
- **Recent decisions on Approvals.** Below what is waiting, Approvals lists the latest approvals
  and rejections: which run, who decided, and the reason they gave.
- **Light mode.** The app follows your system's light or dark setting, and switches when you
  change it.
- **A Menu button on narrow windows.** Below about 640 px wide, one Menu button holds every page,
  so Pipelines, Runs, Approvals and Settings stay reachable.
- **A Fix button for every "Needs setup" item.** Each missing item says what is missing in plain
  words (no setting names like `JIRA_BASE_URL`) and has a button that fixes it in place: a form
  for keys and connections (Jira, GitHub, model providers) with **Test connection** for Jira and
  GitHub, the Add an AI tool window, the Terminal command to install a program or sign in to
  Claude with **Copy** and **Check again**, or a link to the right Settings page or step. After
  each fix the list checks again and shows **Ready**. The Chat can fill these in too, and asks
  you to type keys yourself on its card.
- **Restore from backup in Settings > General**, next to Back up now. Choose the .zip, read what
  will be replaced, and confirm. Agentline checks the file, restarts, restores it before it
  opens any data, keeps your current data as a safety copy, and tells you on the next load
  whether it worked. A failed restore changes nothing. The Chat can start a restore as well.

### Changed

- **OpenRouter no longer defaults to a free model.** Free models are rate-limited and often
  fail, so setup now picks Claude Haiku through OpenRouter (`haiku-openrouter`), a reliable
  low-cost model. Add models lists the recommended model first and free ones last, labelled
  "free, may be slow or rate-limited". You can still choose a free model yourself.
- **Problems speak plain words.** A failed run's problem reads like "Nightly tests failed at
  step tests" with one plain sentence about the cause. The raw error is under **Technical
  details**. Chat apps and the CLI use the same words.
- **The triage panel tells the truth.** When automatic triage is off it says so, offers
  **Triage this failure** for just this one, and links to the setting that turns it on.
- **"Ready" means ready.** A pipeline that still holds a template's example values, an empty
  required value, a folder that doesn't exist on this computer, a program that isn't installed,
  or an environment missing from the settings file now shows **Needs setup** with a Fix item that
  points at the step and the value. Starting it is refused the same way. The Nightly tests
  template now marks its two values to fill in with `change-me`.
- **Save anyway?** After a failed **Test connection**, the Save button reads **Save anyway** and
  says the test failed. Messages in Fix forms no longer move the buttons under the pointer.
- **An open run page notices changes made elsewhere.** After a run ends, its page still checks
  every 10 seconds, so a retry from the Chat, the CLI or a chat app shows up.
- **The approval message matches the run.** Approving the last step says "The run is done."
  instead of "The run goes on."
- **You see what you approve.** The approval banner shows the whole output of the step before
  it (every field, in the order the step lists them), folded with "Show all" when it is long.
- **Approve and Reject confirm right away.** A message at the bottom says what happened, and the
  run list, the run page and the Approvals count all update at once.
- **Approvals lead with the pipeline.** Each card starts with the pipeline's name and run number,
  the question in one line, and how long it has waited. The run id moved to a link at the bottom.
- **The gallery says what is still missing here.** Template cards say "Ready to use" or name only
  what this computer still needs, instead of a fixed list.
- **Names with spaces work.** Type "My nightly tests" and the pipeline is saved as
  `my-nightly-tests`; the form says so instead of greying out Create.
- **Fewer technical words.** The Chat's picker says "AI tool" and shows names like "Claude Code".
  Steps in the editor use plain labels; settings most steps don't need (turns, time limits,
  retries, the raw trigger) are under Advanced. Graph cards say what a step does instead of
  showing `{{...}}` templates. Settings no longer shows the config file path at the top of every
  tab (it is under General). Messages that pointed to "Settings → Harnesses" now say
  "Settings → AI tools".
- **Ratings use words.** "Good" and "Not good" with icons replace the thumb emoji.
- **Run details are tidier.** Time, cost and the step table fold under "Details" below the
  Result.
- **Rejecting is no longer a failure.** When you reject at an approval step, the run ends
  **Rejected** and says who rejected it and why. It doesn't show as failed, open a Problem or
  start AI triage, and Insights count it separately. Retry asks for approval again. Runs
  rejected before this version still show as failed.
- **Background AI is off unless you turn it on.** Automatic failure triage is now off by
  default, like automatic reviews, so no AI money is spent that you didn't ask for. A failure
  caused by a missing setting is still explained at once, for free. A background job now gets
  3 minutes instead of 10.
- **The daily background AI budget can't be passed without you seeing it.** A background job
  that is stopped before its AI answers now counts at an estimate, marked as estimated, and
  work already running counts before a new job starts.
- **`agentline serve` keeps its files in the data folder.** Started without `--config` or
  `--pipelines`, it uses the data folder's settings and pipelines instead of the folder you
  ran it from, unless that folder has an `agentline.toml`. It prints which ones it uses.
- Chat app messages point to **Settings → Chat apps**.
- Postgres is marked experimental: it is untested against a real server, and SQLite is the
  supported store for 1.0. Agentline warns once when it is used.
- The user guide and README now say how to get Agentline today: build the Mac app from source
  (`macos/scripts/build_app.sh --backend --install`) or use it in a browser with
  `agentline serve`. They explain how to open an unsigned copy someone else built.

### Fixed

- **A crafted backup can no longer start a second restore.** Restore skips the parts of a data
  folder that belong to a running engine (a waiting restore, locks, checkouts) and refuses a
  backup that would unpack to too many files or too much data, so a malicious .zip can't fill
  your disk. Two restores in the same second keep both safety copies.

- Opening the sign-in link in a tab that already shows the app now signs you in.
- The Start dialog's text box is announced as "Input", and its error is tied to it.
- Logs keep following when a panel opens beside them.
- Opening data made by a newer Agentline prints one plain sentence ("This data was made by a
  newer Agentline…") instead of a traceback.
- The 1.0.0-rc.1 notes and user guide promised a signed download (`.dmg`). There is none yet:
  the signing script exists, but no build has been signed or notarized, because the project has
  no Apple Developer account so far.

## [1.0.0-rc.1] - 2026-12-16

The first release candidate for 1.0: someone with no coding background can go from opening the
app to reading a result in a few minutes, without a terminal, JSON or YAML.

### Added

- **Pipelines home.** Pipelines opens on a card per pipeline, showing what it does, how its last
  run went and whether anything needs fixing. Open and Run are on each card.
- **Template gallery.** New pipeline shows the templates as cards that say what each one needs
  ("Works with any AI provider", or "Needs Claude Code, GitHub and Jira"). You only choose a
  name.
- **A starter pipeline that works on a fresh install.** `summarize-and-approve`: paste some
  text, AI summarizes it, and you approve the summary. The Mac app sets it up on first launch,
  and "Try the starter pipeline" opens it after setup.
- **"Needs setup" instead of "invalid".** A pipeline that this computer can't run yet (an AI
  tool that isn't added, a missing model or key, missing Jira or GitHub settings) stays in the
  list with a Needs setup badge. Start a run lists each missing item with a "Fix:" line that
  names the exact setting. No run starts until it is fixed, so nothing fails halfway.
- **Problems for runs that couldn't start.** When a schedule, Jira ticket or other trigger hits
  a pipeline that needs setup, you get one entry in Problems instead of a failed run each time.
- **Approve where you read.** A run waiting at an approval step shows the question with
  Approve, Reject and a comment box, on the run page and in the step's panel.
- **Results you can read.** A finished run opens on its Result, laid out as text, labelled
  fields and lists, with Copy and Save. A failed run says which step it stopped at and why, in
  a sentence.
- **Start run form.** A pipeline that takes structured input gets a form with one field per
  value, instead of a JSON box ("Edit as JSON" is still there).
- **Formatted text** (headings, lists, bold, code, links) in Chat replies, run conversations,
  approval questions and results.
- **Background AI budget** (Settings > General > Background AI). Automatic failure triage,
  run reviews and similar background work run one at a time from one queue, under a daily
  budget. You can turn triage and reviews on or off, and see and cancel recent jobs. A job
  skipped by the budget says why. Work you ask for yourself never counts against the budget.
- **Signed and notarized Mac builds.** `macos/scripts/sign_and_notarize.sh` signs the app with
  a Developer ID, notarizes it with Apple and staples the ticket, so the app opens without
  Gatekeeper warnings on other Macs.
- **Back up now** (Settings > General, `agentline backup`). Saves one .zip with your run
  history, settings, people, chat app links, Chat conversations, artifacts, pipelines and
  lessons. API keys are left out unless you run `agentline backup --include-secrets`.
  `agentline restore <file.zip>` puts a backup back while the engine is stopped and keeps the
  folder it replaces.
- A [user guide](docs/user-guide.md) for people who use the app.

### Changed

- **First-run setup is one step:** "Connect an AI provider" (a Claude subscription, an
  OpenRouter, Anthropic or OpenAI key, or Ollama). The app picks the AI tool for the Chat by
  itself; you can change it in Settings.
- **A simpler top bar:** Pipelines, Runs, Approvals and Settings. Problems, Lessons, Insights,
  Costs, Logs and App reports are under **More**, each with a one-line description. A count on
  More means something there needs you.
- **Plain words.** "Harnesses" are now "AI tools", gates are "Approval steps", and a dry run's
  "Payload" is its "Input". Statuses read Failed, Needs you, Waiting for approval and Retrying.
  Runs are named "pipeline #3".
- Empty Runs and Approvals pages say what to do next, with a button to do it.
- The pipeline graph opens at a readable size; tall graphs start at the top and scroll.
- **Automatic run reviews are off by default.** A run is still reviewed when you ask, or after
  you rate it badly. Turn automatic reviews on under Settings > General > Background AI.
- A model that doesn't answer gives up after 60 seconds with a clear message, instead of
  hanging for up to 10 minutes. You can change the limit per step or with
  `AGENTLINE_MODEL_TIMEOUT`.
- Failures caused by settings (a missing key, an AI tool that isn't set up, a rejected key)
  are explained right away, with the setting to fix, without paying for an AI diagnosis.
- Dry runs work on pipelines whose AI tools aren't set up yet. Dry-run log lines are marked
  `[dry run]`, and dry runs never show up in run history or costs.
- Updating agentline upgrades its database automatically and keeps a backup copy of the old one
  next to it. A database from a newer version is refused with a clear message instead of being
  damaged.
- Every saved change to run history is flushed to disk, so a power cut can't lose the record of
  something that already happened (such as an opened pull request).
- Reading run lists and run pages no longer waits for the engine's writes.
- The Mac app shows the release version (`1.0.0-rc.1`) in About, and the engine reports the
  same version.

### Fixed

- The Mac app no longer shows a macOS Keychain prompt when it opens a new data folder. Keys
  that older versions kept in the Keychain are still moved to `secrets.env`, once, for data
  folders those versions used.
- A pipeline that was fine on one Mac no longer disappeared from the list ("No pipelines
  loaded") on a Mac where its AI tool wasn't set up.
- The starter pipeline and the `pr-review` template are valid on a clean install.
- New pipelines made on a fresh install were wrongly switched to Claude Code by a one-time
  settings upgrade, which made them invalid.
- A pipeline card's Run button opens Start run for that pipeline.
- With only a Claude subscription connected, the starter pipeline asked for an OpenRouter
  key. Steps that don't name an AI tool now use the one picked in setup, and the graph shows
  it.
- A run that ends with an approval shows what was approved (for example the summary) as its
  Result, with its fields in the order the step declares, not the approval record.
- The Review panel said runs are reviewed automatically while automatic reviews are off.
- Automatic triage could stay "running" for minutes. It now has a time limit, and a triage
  interrupted by a restart is shown as failed and can be redone.
- The Chat could hang for minutes when a model didn't answer.
- Dry runs of templates answered with "Unprocessable Entity" and file paths; they now list
  the problems in sentences.

### Security

- `agentline serve` always requires a sign-in token, also on localhost. It prints a sign-in
  address that includes the token; open that address once in your browser to sign in.
- The engine refuses requests whose host name it doesn't know, which blocks DNS-rebinding
  attacks from web pages. It also refuses API calls from other websites' pages. To use a tunnel,
  start `serve --allow-host your-tunnel.example`; signed webhooks still work under any name.
