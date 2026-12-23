# Phase 117: open the page at start

Approach: Direct (an option of an existing command).

`agentline serve --open` opens the browser signed in once the engine answers; `demo.studio --open` does the same. Every
start makes a new sign-in token that is never written down (phase 62), so a bookmark or an old tab asks to sign in after
a restart; this is the short way back in without changing that rule.

- The token isn't in the browser's command line, where other people on the computer could read it. The browser gets a
  temporary file that only the person can read, which leads to the page. A normal stop removes it (`cli/openpage.py`).
- A restart from the page doesn't open a second tab.
- Tried with the real `serve` and Chrome opening the file; the browser itself was started by a stand-in script.
