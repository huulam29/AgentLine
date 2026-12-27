# Phase 129: Ask for changes keeps the earlier steps

Approach: Spec Kit (specs/035-keep-earlier-steps), Lane 2.

`tryagain.kept_steps` picks the steps before the ones that wrote the result whose results are safe to keep;
`Scheduler.submit(reuse=)` completes them in the transaction that creates the new run. The step's detail has `kept_from`
(the earlier run), the run page says so, and `usual.py` leaves such runs out. `fresh: true` turns it off.

Nothing is kept when the pipeline's file or an instruction file was written after the earlier run started. A change in
Settings (another model) doesn't count: the kept result was made with the old one.

Not kept yet, though it would save the most: steps that run for each item.
