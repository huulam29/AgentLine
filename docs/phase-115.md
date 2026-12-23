# Phase 115: very long texts

Approach: Direct.

The app itself takes them: 3 MB started in 0.3 s and 13 MB in 2 s, and lists and pages stayed quick. The AI model often
can't. That refusal (OpenAI and compatible servers, Anthropic, llama.cpp, Claude Code) had no plain words, and in the
Chat a long conversation was recorded as a crash of agentline. `modelerrors.too_long` now says that the text, or the
conversation, is too long and what to do.

The messages it looks for come from the providers' known wording, not from real calls.
