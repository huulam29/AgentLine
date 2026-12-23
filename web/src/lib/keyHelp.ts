// Where an API key comes from, for someone who has never made one (Add models > connect).
export interface KeyHelp {
  /** what the link says */
  place: string;
  link: string;
  make: string;
  starts: string;
  cost: string;
}

export const KEY_HELP: Record<string, KeyHelp> = {
  OPENROUTER_API_KEY: {
    place: "openrouter.ai/settings/keys",
    link: "https://openrouter.ai/settings/keys",
    make: "Create a key with any name, and copy it.",
    starts: "sk-or-",
    cost: "You pay OpenRouter for what you use. Most models need some credit on your account there.",
  },
  ANTHROPIC_API_KEY: {
    place: "platform.claude.com/keys/api-keys",
    link: "https://platform.claude.com/keys/api-keys",
    make: "Create a key with any name, and copy it.",
    starts: "sk-ant-",
    cost: "You pay Anthropic for what you use, with credit on your account there. A Claude Pro or Max plan doesn't include this.",
  },
  OPENAI_API_KEY: {
    place: "platform.openai.com/api-keys",
    link: "https://platform.openai.com/api-keys",
    make: "Create a secret key with any name, and copy it.",
    starts: "sk-",
    cost: "You pay OpenAI for what you use, with credit on your account there. A ChatGPT plan doesn't include this.",
  },
};

/** A key that plainly belongs to another provider, as a sentence. It is only a hint: the test
 * against the provider decides. */
export function keyMixUp(env: string, key: string): string | null {
  const k = key.trim();
  const from = k.startsWith("sk-or-")
    ? "OPENROUTER_API_KEY"
    : k.startsWith("sk-ant-")
      ? "ANTHROPIC_API_KEY"
      : null;
  if (!KEY_HELP[env] || !from || from === env) return null;
  const name = from === "OPENROUTER_API_KEY" ? "OpenRouter" : "Anthropic";
  return `This looks like a key from ${name}. Go back and choose ${name} to use it.`;
}
