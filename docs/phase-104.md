# Phase 104: the first ten minutes

Approach: Direct (known failing behaviour, found by going through an empty studio as a newcomer).

## Diagnosis

- **Start a run > Connect** never saved a key, with the button or with Enter (also in 1.0.0). Its form sat
  inside the Start a run form; the browser reloaded the page and the key was gone. `SecretForm` is now a group,
  not a form, so it can stand anywhere. A golden-path test connects a provider from there.
- A key pasted with a space around it was saved with it and refused by every provider. `set_secret` strips it.
- A provider without credit, the likeliest first failure, showed its JSON and sent people to the Chat, which
  needs the same provider.

## Changed

- `lib/keyHelp.ts`: where each key comes from, what it costs, how it starts; a hint for another provider's key.
- First-run setup goes on by itself when the connected source has a model that is already set up. "Skip for now"
  holds for the window it was chosen in.
- A step that names no AI asks for any provider (`kind: "connect"`), once per pipeline, not for OpenRouter once per
  step. The setup window opens on top and returns to the run that was being started.
- `modelerrors.py` explains provider errors; `classify_locally`, Problems and the run page (`failure`) use it. An
  account without credit isn't tried again.
- Insights says that there is nothing yet instead of drawing an empty chart.

## Also fixed

A background AI job (triage, review) picked up just as the engine stops stayed "running" until its lease ran out, and
lost an attempt. It is queued again now. `test_budget_reached_skips...` failed now and then because of this, not
because the machine was busy, as I had assumed in phase 100.

## Not checked

The links were opened without signing in: they lead to each provider's sign-in or key page. The steps behind the
sign-in are from general knowledge. No real key was used.
