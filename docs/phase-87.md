# Phase 87: everyday actions

Approach: Spec Kit (specs/019-everyday-actions, written by hand). Lane 2.

- `web.read`: the address may come from a run's input or an AI, so `_connect` checks every address a
  name resolves to and connects to those same addresses (no second lookup), on each redirect.
  `allow_local: true` must be a literal in the YAML.
- `file.save`: no folder means `<home>/files` (not in backups). The effect's check is "a file with
  this name and exactly this content is there". `append` twice with the same text after a crash is
  therefore safe, but a deliberate second append of the same text in a new run still appends.
- `email.send`: SMTP with the account's app password (`SMTP_USER`, `SMTP_PASSWORD`; `SMTP_HOST`,
  `SMTP_PORT`, `SMTP_FROM` when needed). `integrations/email.HOSTS` knows the common providers.
  A connection to this computer isn't encrypted (Proton Bridge, tests).
- Outputs are stored with fields in alphabetical order; `plainvalue.py` puts title and summary first.
- Known by both sides: `plainvalue.to_text` and the web's Copy lay a value out the same way. Change
  both together.

## Not done / limits

- No sign-in to pages, no JavaScript, no PDF from the web (a PDF can be given as a run's file).
- Plain-text email only, no attachments. Microsoft accounts often refuse app passwords for SMTP; there
  is no OAuth sign-in.
- Tested against servers in the test process only: no real mail provider was used.
