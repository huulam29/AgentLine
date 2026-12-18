import { describe, expect, it } from "vitest";
import { READABLE_ZOOM, readableViewport } from "./viewport";

describe("readableViewport", () => {
  it("centers a small graph at 100%", () => {
    expect(readableViewport({ x: 0, y: 0, width: 200, height: 100 }, { width: 1000, height: 600 })).toEqual({
      x: 400,
      y: 250,
      zoom: 1,
    });
  });

  it("shrinks a graph that fits at a readable size", () => {
    const v = readableViewport({ x: 0, y: 0, width: 1000, height: 500 }, { width: 864, height: 600 });
    expect(v.zoom).toBeCloseTo(0.8);
  });

  it("never goes below the readable zoom: a tall graph starts at the top", () => {
    const v = readableViewport({ x: 10, y: 50, width: 400, height: 2000 }, { width: 800, height: 600 });
    expect(v.zoom).toBe(1);
    expect(v.y).toBe(32 - 50);
    expect(v.x).toBe((800 - 400) / 2 - 10);
    const wide = readableViewport({ x: 0, y: 0, width: 3000, height: 3000 }, { width: 800, height: 600 });
    expect(wide.zoom).toBe(READABLE_ZOOM);
    expect(wide).toMatchObject({ x: 32, y: 32 });
  });
});
