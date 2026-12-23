// Printing a run's result ("Print or save as PDF"): the browser's own print window with the page
// laid out by styles/run-page.css. Paper is white, so the light colors are used for the print.
import { isMacApp } from "./native";

/** The Mac app's web view has no print window; there, Save as a Word document does the job. */
export const canPrint = (): boolean => typeof window !== "undefined" && typeof window.print === "function" && !isMacApp();

/** Use the light colors while the page prints; returns the undo. */
export function lightWhilePrinting(win: EventTarget = window, root: HTMLElement = document.documentElement): () => void {
  let was: string | undefined;
  const before = () => {
    was = root.dataset.theme;
    root.dataset.theme = "light";
  };
  const after = () => {
    if (was === undefined) return;
    root.dataset.theme = was;
    was = undefined;
  };
  win.addEventListener("beforeprint", before);
  win.addEventListener("afterprint", after);
  return () => {
    win.removeEventListener("beforeprint", before);
    win.removeEventListener("afterprint", after);
    after();
  };
}
