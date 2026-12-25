import { expect, it } from "vitest";
import { KEY_HELP, keyMixUp } from "./keyHelp";

it("notices a key from another provider, and only then", () => {
  expect(keyMixUp("OPENROUTER_API_KEY", " sk-ant-abc")).toContain("choose Anthropic");
  expect(keyMixUp("OPENAI_API_KEY", "sk-or-abc")).toContain("choose OpenRouter");
  expect(keyMixUp("OPENROUTER_API_KEY", "sk-or-abc")).toBeNull();
  expect(keyMixUp("OPENROUTER_API_KEY", "sk-abc")).toBeNull();
  expect(keyMixUp("HOMELAB_API_KEY", "sk-ant-abc")).toBeNull();
  for (const h of Object.values(KEY_HELP)) expect(h.link).toBe(`https://${h.place}`);
});
