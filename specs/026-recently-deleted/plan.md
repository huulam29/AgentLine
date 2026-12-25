# Implementation Plan: Recently Deleted

**Branch**: `phase-96-polish` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

Lane 1 (Q1 yes: a Chat action and routes are added; Q4 no: it makes a deletion recoverable; Q5 yes).

`trash.py` keeps `<home>/deleted/<time>-<id>/{deleted.json, files/...}`; `api/deleted.py` has the routes
(and takes over `DELETE /pipelines/{name}`, same answer); `DeletedPipelines.tsx` at the end of Pipelines;
Chat `deleted_pipeline` with DELETED PIPELINES in LIVE STATE. Backups include the folder.
