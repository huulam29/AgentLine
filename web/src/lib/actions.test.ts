import { describe, expect, it } from "vitest";
import type { ActionInfo } from "../types";
import { actionGroups, otherOptions, paramText, withForAction } from "./actions";

const p = (name: string, more = {}) => ({ name, label: name, kind: "text" as const, required: false, ...more });
const infos: Record<string, ActionInfo> = {
  "email.send": { title: "Send an email", group: "Everyday", params: [p("to"), p("text", { takes: "result" })] },
  "chat.send": { title: "Send a chat message", group: "Everyday", params: [p("text", { takes: "result" })] },
  "shell.run": { title: "Run a command", group: "Code", params: null },
};

describe("actions as forms", () => {
  it("groups the picker, everyday first, unknown ones last", () => {
    const g = actionGroups(infos, ["my.own", "shell.run", "chat.send", "email.send"]);
    expect(g.map((x) => x.group)).toEqual(["Everyday", "Code", "Other"]);
    expect(g[2].items).toEqual([{ name: "my.own", title: "my.own" }]);
  });
  it("starts the main text with what the step reads", () => {
    expect(withForAction(infos, "", "email.send", undefined, "draft")).toEqual({ text: "{{draft}}" });
    expect(withForAction(infos, "", "email.send", undefined, undefined)).toBeUndefined();
  });
  it("keeps what both ask for, and options it doesn't know", () => {
    const was = { to: "a@b.c", text: "Hi", extra: 1 };
    expect(withForAction(infos, "email.send", "chat.send", was, "draft")).toEqual({ text: "Hi", extra: 1 });
    expect(withForAction(infos, "email.send", "shell.run", was, "draft")).toEqual(was);
  });
  it("shows lists as lines and leaves the rest to the raw editor", () => {
    expect(paramText(["a", "b"])).toBe("a\nb");
    expect(paramText({ a: 1 })).toBeNull();
    expect(otherOptions(infos["chat.send"].params!, { text: "x", n: 2 })).toEqual({ n: 2 });
  });
});
