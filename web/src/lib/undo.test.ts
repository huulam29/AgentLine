import { describe, expect, it } from "vitest";
import type { Model } from "../types";
import { EMPTY, rebase, record, redo, undo, type Snap } from "./undo";

const model = (ids: string[], more: Partial<Model> = {}): Model => ({
  name: "p", version: 1, description: null, trigger: null, budget_usd: null, issues: [],
  nodes: ids.map((id) => ({ id, type: "agent", fields: { type: "agent" } })),
  edges: ids.slice(1).map((dst, i) => ({ src: ids[i], dst, chain_index: 0 })),
  ...more,
});
const snap = (m: Model, files = {}): Snap => ({ model: m, files });

describe("undo", () => {
  it("goes back and forward, and a new change ends the way forward", () => {
    let t = record(EMPTY, snap(model(["a"])), 0);
    t = record(t, snap(model(["a", "b"])), 10);
    t = record(t, snap(model(["a", "b", "c"])), 20);
    expect(t.past).toHaveLength(2);
    t = undo(undo(t));
    expect(t.now!.model.nodes).toHaveLength(1);
    expect(undo(t)).toBe(t);
    t = redo(t);
    expect(t.now!.model.nodes).toHaveLength(2);
    t = record(t, snap(model(["a", "x"])), 30);
    expect(redo(t)).toBe(t);
  });
  it("ignores new issues and a file that was only read", () => {
    let t = record(EMPTY, snap(model(["a"])), 0);
    t = record(t, snap(model(["a", "b"])), 1);
    t = record(t, snap(model(["a", "b"], { issues: [{ path: "x", message: "y" } as never] })), 2);
    t = record(t, snap(model(["a", "b"]), { "p.md": "hi" }), 3);
    expect(t.past).toHaveLength(1);
    expect(undo(t).now!.files).toEqual({ "p.md": "hi" });
  });
  it("takes fast typing in a file as one change", () => {
    let t = record(EMPTY, snap(model(["a"]), { p: "" }), 0);
    for (const [i, text] of ["h", "he", "hey"].entries()) t = record(t, snap(model(["a"]), { p: text }), 5000 + i * 100);
    expect(t.past).toHaveLength(1);
    t = record(t, snap(model(["a"]), { p: "hey you" }), 9000);
    expect(undo(t).now!.files.p).toBe("hey");
  });
});

describe("after a save", () => {
  it("an older snapshot takes the new places in the file", () => {
    const saved = model(["new", "b"]);
    saved.edges[0].chain_index = 4;
    const old = model(["old", "b"]);
    old.nodes[1].prev_id = "gone";
    const r = rebase(old, saved);
    expect(r.edges[0].chain_index).toBeUndefined();
    expect(r.nodes[1].prev_id).toBeUndefined();
    expect(rebase(model(["new", "b"]), saved).edges[0].chain_index).toBe(4);
    const renamed = model(["now", "b"]);
    renamed.nodes[0].prev_id = "new";
    expect(rebase(renamed, saved).nodes[0].prev_id).toBe("new");
  });
});
