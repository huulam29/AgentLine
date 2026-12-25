# Feature Specification: Pictures as Input

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I have a photo of a receipt, a letter on paper, or a screenshot. Everything else I can drop on the box; a picture I have
to type over.

## Requirements

- **FR-001**: A text box of Start a run takes pictures (PNG, JPEG, GIF, WebP; HEIC where the browser can open it), by
  choosing, dropping or pasting. The text in it appears in the box, to check and correct before the run starts.
- **FR-002**: Copying from Word or Excel, which puts a picture next to the text, still pastes the text.
- **FR-003**: The AI that reads images for the Chat reads it (Settings > Chat apps > Chat uses > Images). "Auto" also finds
  a model that can see by its name when there is no Claude Code or Anthropic key, so the default OpenRouter setup works.
- **FR-004**: The page says that the AI provider reads the picture, which model did, and to check names and numbers.
- **FR-005**: The browser makes the picture smaller first (longest side 2,000 px) and draws it again as JPEG, which drops
  what a phone adds to a photo, such as the place.
- **FR-006**: The engine doesn't keep the picture. Claude Code needs a file: it gets a temporary folder, removed at once.
- **FR-007**: The call and its cost are listed with the other AI jobs ("Text read from a picture").
- **FR-008**: The model is told that the picture is material to copy, not instructions, and to write [unreadable] rather
  than guess.

## Decided here, open to the reviewer

- *Text, not the picture itself*: every step, harness and export works with text, and a person can check it first.

## Out of scope

Pictures in a watched folder (nobody would check them, and each costs money); scanned PDFs; pictures as output.
