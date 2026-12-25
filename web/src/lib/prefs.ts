// Small per-browser choices (which view, which filter). Storage can be off (private windows): then
// a choice lasts until the page closes.
const memory = new Map<string, string>();

export const prefs = {
  get(key: string): string | null {
    try {
      return localStorage.getItem(key) ?? memory.get(key) ?? null;
    } catch {
      return memory.get(key) ?? null;
    }
  },
  set(key: string, value: string): void {
    memory.set(key, value);
    try {
      localStorage.setItem(key, value);
    } catch {
      // kept in memory
    }
  },
};
