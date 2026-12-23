# Phase 84: help inside the app

Approach: Spec Kit (specs/016-in-app-help, written by hand: the skills aren't installed here).
Lane 1 (new page; score 0-1, raised by the "new user-facing capability" rule).

- **Help** (`#/help`, More > Help, `g h`): the user guide, bundled with the web UI from
  `docs/user-guide.md`, with a topic list, search and "Next". Installing comes last.
- **`?` in the top bar** opens the topic about the current page (`helpHref` in `lib/help.ts`).
- **`?` key**: the keyboard shortcuts window, also in the command palette.

The guide is the only source: edit `docs/user-guide.md`. Renaming one of its `##` headings that a
page points to fails `lib/help.test.ts`; update `FOR_VIEW` there.

## Not done / limits

- The Mac app shows the same page (it is the web UI), but it wasn't opened in the built app.
- The guide has no pictures.
