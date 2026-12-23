# Phase 119: guide check, and a longer answer that is refused

Approach: Direct.

- Every bold name in the user guide was compared with the app's texts by a script; they match. Corrected: `serve --open`
  is only in versions after 1.0.0, where the version is shown in a browser, and what to do when the port is used.
- When an answer was cut and the model refuses to write twice as much, the step now gives the "cut off" reason (phase
  116) instead of the provider's message.
