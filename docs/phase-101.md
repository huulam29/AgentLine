# Phase 101: review of phases 94-100

Approach: Direct. A read-through of the newest engine code, and an upgrade of data made by the released 1.0.0.

## Fixed

- **Deleting a pipeline kept on another disk** could lose it: when its files were copied but could not all be
  removed, the clean-up removed the complete copy. The copy now stays in Recently deleted, and the message
  says so. (Introduced in phase 99, never released.)
- **A pipeline could feed itself**: saving into the folder it watches was compared as text. A link to that
  folder, or `offers` for `Offers` on a Mac, is the same folder: each result would have started another run.
- A last result that contains `</last_result>` can't end its own frame in the instructions any more.
- Icon names are checked by the compiler; one was missing.

## Checked

- Data made with 1.0.0 (a run done, one rejected, one waiting for approval) opens with a backup made first. The
  waiting run was corrected, approved and finished; costs match. 1.0.0 then refuses the upgraded data with
  a clear message and changes nothing.
