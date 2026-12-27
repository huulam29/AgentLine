# Phase 126: what a run usually takes

Approach: Spec Kit (specs/032-usual-time-and-cost), Lane 1.

`usual.py` reads the last 12 finished runs of a pipeline: median working time and cost, and the time of each step. Start a
run shows it under the form; the run page shows it for the step that works. After a change of model the first few runs
still show the old numbers, until the median moves.
