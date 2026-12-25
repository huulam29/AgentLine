# Implementation Plan

- `usual.py`: computed on read, kept a minute per pipeline for the run page, which asks every second.
- API: `usual` in `GET /api/runs/start-info` and, while a run goes, in `GET /api/runs/{id}`. Nothing is stored.
- Web: `lib/usual.ts` for the words; `StartRun.tsx`, `RunView.tsx`.
