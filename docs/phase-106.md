# Phase 106: windows by keyboard

Approach: Direct (known failing behaviour, found by driving every window with the keyboard only).

- Of 13 windows, four let Tab go to the page behind them, three opened without the focus, and six ignored Escape.
- `web/src/lib/windowKeys.ts` does it for all `.modal-backdrop` windows at once: focus goes into the one on top, stays
  there and returns to what opened it. A button marked `data-esc` is what Escape presses (Cancel, Close or Back).
- **Escape asks before it throws away typed text**, also in the windows that already closed on Escape (schedule,
  questions, folder). Setup and the page that shows a person's token once still don't close on Escape.
- A new window needs only the `modal-backdrop` class, `role="dialog"` with a name, and `data-esc` on its way out.
- Reviewed again without findings: `gateedits.py`, `runforget.py`, `ledger/forget.py`.
