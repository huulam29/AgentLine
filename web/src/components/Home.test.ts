import { describe, expect, it } from "vitest";
import type { PipelineSummary } from "../types";
import { pipelineMatches } from "./Home";

const p = { name: "weekly-update", pipeline: "weekly-update", description: "Tóm tắt đơn hàng mỗi tuần" } as PipelineSummary;

describe("the search on Pipelines", () => {
  it("finds every word, in the name or the description, without accents or case", () => {
    expect(pipelineMatches(p, "")).toBe(true);
    expect(pipelineMatches(p, "Weekly DON hang")).toBe(true);
    expect(pipelineMatches(p, "weekly invoice")).toBe(false);
  });
});
