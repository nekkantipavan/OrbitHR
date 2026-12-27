import { describe, expect, it } from "vitest";
import { toCsv } from "./csv";

describe("toCsv", () => {
  it("quotes commas and quotes, and defuses formulas", () => {
    expect(toCsv(["a", "b"], [["x, y", 'say "hi"'], ["=1+1", -5]])).toBe('a,b\r\n"x, y","say ""hi"""\r\n\'=1+1,-5\r\n');
  });
});
