# Implementation Plan: Help Inside the App

**Spec**: [spec.md](spec.md)

The web build imports `docs/user-guide.md` as text (Vite `?raw`) in its own file, loaded when Help
first opens. `lib/help.ts` splits it into topics, joins the file's wrapped lines, and searches it;
`components/Help.tsx` and `components/Shortcuts.tsx` show it. No engine or API change.

**Constitution check**: web UI only; nothing leaves the computer; text is rendered as React
elements, never as HTML. No Chat action: Help changes nothing.
