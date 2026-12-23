# Phase 105: everyday windows

Approach: Direct. Every everyday window was opened on a desktop and a phone and read as a newcomer (28 checks for
nested forms, names, labels, tap sizes and sideways scrolling).

## Changed

- **Chat without an AI**: a notice with "Connect an AI" that opens setup and comes back. The panel had named Claude
  Code as the default (`claude-code` left over from before phase 44); the server uses the built-in tool.
- **Chat errors** use `modelerrors.for_chat`: no credit, refused key, busy, and so on, in plain words. The built-in
  Chat's first import (about a second, longer on a cold disk) runs in a thread: it stopped every other request.
- **Long windows** (`.modal-foot`): the buttons stick to the bottom.
- **Editor side panel**: "What it asks for" with the questions; the starting step and JSON template are under
  Advanced; drawing help only with the graph.
- `touch.css` also covers windows drawn outside `.app` (portals).
- Plain words on the AI tools and MCP pages.

## Not checked

The Chat was tried with a stand-in provider only. No component test covers the notice; its rule (`defaultChoice`) has
unit tests.
