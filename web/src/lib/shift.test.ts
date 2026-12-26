import { addDays, chipColours, weekStart } from "./shift";

describe("chipColours", () => {
  it("tints the background and darkens the text from the shift colour", () => {
    expect(chipColours("#e0a100")).toEqual({ background: "rgba(224, 161, 0, 0.16)", color: "rgb(123, 89, 0)" });
  });
  it("falls back to grey for a value that is not a colour", () => {
    expect(chipColours("red").background).toBe("rgba(91, 107, 120, 0.16)");
  });
});

describe("weeks", () => {
  it("finds the Monday on or before any day, Sunday included", () => {
    expect(weekStart("2025-01-06")).toBe("2025-01-06");
    expect(weekStart("2025-01-08")).toBe("2025-01-06");
    expect(weekStart("2025-01-12")).toBe("2025-01-06");
    expect(weekStart("2025-01-13")).toBe("2025-01-13");
  });
  it("adds days across a month end", () => {
    expect(addDays("2025-01-30", 3)).toBe("2025-02-02");
    expect(addDays("2025-01-06", -7)).toBe("2024-12-30");
  });
});
