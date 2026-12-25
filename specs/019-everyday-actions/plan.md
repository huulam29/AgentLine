# Implementation Plan: Everyday Actions

**Spec**: [spec.md](spec.md). Lane 2 (new actions, HTTP API, host files, over 400 lines).

## Constitution Check

- Durability: `file.save` has a `check`; `email.send` signs in before its effect and halts on an
  unknown outcome; `web.read` only reads. Pass.
- Secrets: `SMTP_PASSWORD` in the secrets file, redacted by name. Pass.
- Tests with servers in the test process. Pass.
- Chat parity: the Chat writes these steps like any other; its guide describes them. Pass.

## Design

1. `integrations/webpage.py` (fetch, HTML to text, RSS / Atom), `integrations/email.py` (SMTP).
2. `actions/everyday.py`; `actions/catalog.py` describes every action's form, served as
   `action_info` in `GET /node-types`.
3. `Action.value_params`: an option written as exactly `"{{step}}"` gets the value itself, so a
   large output is saved whole and a list stays a list. `Action.check_params`: validator messages.
4. Preflight and `POST /connections/email/test`.
5. Web: `lib/actions.ts`, `ActionOptions.tsx`; Add a step lists the three.
