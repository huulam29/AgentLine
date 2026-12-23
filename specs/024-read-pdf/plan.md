# Implementation Plan: Read PDF files

**Branch**: `phase-94-pdf` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

Lane 1 (Q1 no: the same routes and the same action; Q2 no; Q3 no; Q4 no; Q5 yes; new capability).

## Constitution check

- Dependencies: `pypdf` (BSD, pure Python, nothing under it) in the `server` extra. The core stays
  stdlib. Writing a PDF reader by hand would be worse than this dependency. Pass.
- Secrets: the child gets no environment beyond what Python needs. Pass.
- Tested: PDFs are written by the tests; no real documents. Pass.

## Design

`pdftext.py` has both sides: `read_pdf(data)` starts `python -m agentline.pdftext`, hands it the bytes
and reads JSON back; `main()` is the child, the only place that imports `pypdf`. `textfiles.read_file`
and `integrations/webpage.read_page` call `read_pdf`.
