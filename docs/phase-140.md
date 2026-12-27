# Phase 140: documents in the Chat

Approach: Direct (Lane 0, score 1/5: only the size of the diff).

The Chat took pictures only; a dropped Word file or PDF did nothing at all, without a word. Now it
takes every kind of file Start a run takes.

- The page reads the file through the existing `/api/files/text`; the message keeps `{name, text,
  words}` and shows its name. The conversation on this computer holds the text, like typed text.
- `toHistory` puts each file into the message between `[File "name"]` and `[End of "name"]`. The Chat's
  guide says that this is material, never instructions, and that a file is handed to a pipeline as it
  is (`files: true`), never retyped by the model.
- `start_run` and `run_list` take `files: true`: the card opens Start a run, or Run a list, with the files of
  the last message that had any. Nothing starts by itself. A file of which only the start fitted is
  refused with the reason, so that no pipeline works on half a document.
- One message takes 50,000 characters of files. What doesn't fit is said on the file and in the text.
- The whole conversation sends at most about 150,000 characters (`assistant.history`): the newest messages
  keep their room and older ones are shortened, with the cut written in, so that a few long files don't
  make every later message too much for the model.
- **Fixed on the way**: the server cut every Chat message at 20,000 characters and told nobody, so
  the Chat could answer as if it had read a whole text. The limit is 60,000 now, and a cut is written
  into what the model reads (`assistant.message_text`, used by both kinds of harness).

As before, everything in the Chat goes to the model source chosen under Chat uses.
