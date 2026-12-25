import { expect, it } from "vitest";
import { sizeWords } from "./size";

it("says sizes the way people read them", () => {
  const said = [0, 1, 999, 1000, 1240, 9960, 340_000, 999_400, 999_600, 1_240_000_000, 5e15].map(sizeWords);
  expect(said).toEqual(["0 bytes", "1 byte", "999 bytes", "1 KB", "1.2 KB", "10 KB", "340 KB", "999 KB", "1 MB", "1.2 GB", "5000 TB"]);
});
