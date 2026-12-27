import { expect, it } from "vitest";
import { addFileText, addedText, CHAT_FILE_ROOM, forChat, tooBig, wordsText, type FileText } from "./files";

const f = (name: string, text: string): FileText => ({ name, text, words: 1, notes: [] });

it("one file fills an empty box as it is", () => {
  expect(addFileText("  \n", f("a.txt", "Hello"))).toBe("Hello");
});

it("several files get their names as headings, the first one too", () => {
  const a = f("a.txt", "Hello");
  const two = addFileText("Hello", f("b.txt", "Bye"), a);
  expect(two).toBe("## a.txt\n\nHello\n\n## b.txt\n\nBye");
  expect(addFileText(two, f("c.txt", "End"))).toBe(`${two}\n\n## c.txt\n\nEnd`);
});

it("typed text stays, without a made-up heading", () => {
  expect(addFileText("My words\n", f("a.txt", "Hello"))).toBe("My words\n\n## a.txt\n\nHello");
  expect(addFileText("Edited", f("b.txt", "Bye"), f("a.txt", "Hello"))).toBe("Edited\n\n## b.txt\n\nBye");
});

it("says sizes and names in words", () => {
  expect(wordsText(1)).toBe("1 word");
  expect(wordsText(1204)).toBe("1,204 words");
  expect(addedText([f("a", ""), f("b", "")])).toBe("Added a and b");
  expect(tooBig({ name: "a", size: 5 })).toBeNull();
  expect(tooBig({ name: "a.txt", size: 11 * 1024 * 1024 })).toContain("10 MB");
});

it("a Chat message takes files up to its room, and says what it left out", () => {
  const small = f("a.txt", "Hello");
  expect(forChat(small, [])).toBe(small);
  const long = forChat(f("b.txt", "word ".repeat(20_000)), [])!;
  expect(long.text.length).toBeLessThan(CHAT_FILE_ROOM + 100);
  expect(long.text).toContain("[The rest of this file didn't fit.]");
  expect(long.notes[0]).toBe("Long: only the first 10,000 words go along.");
  expect(forChat(small, [long])).toBeNull();
});
