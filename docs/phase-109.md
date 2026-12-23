# Phase 109: an AI on your own computer

Approach: Direct (bug fixes and wording, found by walking the Ollama setup with a stand-in server on its real port).

- **Setup said nothing about getting Ollama**, showed `<urlopen error [Errno 61]…>` when it wasn't running, and ended
  in "Connected: 0 models" when it had none. Now: three steps with links, a plain message, and "It answers, but it has
  no models yet" with Check again. Models that don't write text (embeddings, speech, images) are no longer listed, for
  any provider.
- **Long texts were cut without a word.** Ollama's default context length is 4k tokens below 24 GB of video memory, and
  it drops what doesn't fit. A step then "succeeded" with a summary of a part. When a server on this computer or the local
  network reports fewer tokens read than the prompt has words, the step fails with what to do
  (`runners/llm.was_cut`); the Chat says that its own instructions do not fit. Only certain cases are caught: a text cut by less than about a quarter
  passes, and so do languages written without spaces.
- **60 seconds was too short** for a model that is still loading: 600 s for a server on this computer or the local
  network (`modeltimeout.is_own_server`). `AGENTLINE_MODEL_TIMEOUT` and a step's `timeout` still win.

Facts from docs.ollama.com (context-length, faq, openai-compatibility), read on 2026-12-23. Not tried with the real
Ollama: it isn't installed here.
