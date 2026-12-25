import { expect, it } from "vitest";
import { fit, isPicture } from "./picture";

it("knows a picture by its name or type", () => {
  expect(isPicture({ name: "Receipt.JPG", type: "" })).toBe(true);
  expect(isPicture({ name: "photo.heic", type: "" })).toBe(true);
  expect(isPicture({ name: "pasted", type: "image/png" })).toBe(true);
  expect(isPicture({ name: "notes.txt", type: "text/plain" })).toBe(false);
  expect(isPicture({ name: "logo.svg", type: "image/svg+xml" })).toBe(false);
});

it("only makes pictures smaller", () => {
  expect(fit(4000, 3000)).toEqual({ width: 2000, height: 1500 });
  expect(fit(3000, 4000)).toEqual({ width: 1500, height: 2000 });
  expect(fit(800, 600)).toEqual({ width: 800, height: 600 });
  expect(fit(9000, 2)).toEqual({ width: 2000, height: 1 });
});
