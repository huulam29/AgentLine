// Where a step keeps its instructions: in the pipeline file, or in a file next to it.
const PROMPT_FILE = /^[\w./-]+\.(md|txt|tmpl|prompt|j2)$/;

/** The file a prompt value names (`{file: x}` or a bare path), or null for inline text. */
export function promptFile(value: unknown): string | null {
  if (value && typeof value === "object" && "file" in value) return String((value as { file: unknown }).file);
  return typeof value === "string" && PROMPT_FILE.test(value.trim()) ? value.trim() : null;
}
