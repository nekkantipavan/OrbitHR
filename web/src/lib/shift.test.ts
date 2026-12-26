import { isShift, rotate } from "./shift";

describe("rotate", () => {
  it("swaps Sun and Moon shift every other week", () => {
    expect([0, 1, 2, 3].map((w) => rotate("SS", w))).toEqual(["SS", "MS", "SS", "MS"]);
    expect([0, 1, 2, 3].map((w) => rotate("MS", w))).toEqual(["MS", "SS", "MS", "SS"]);
  });
  it("keeps General shift fixed", () => {
    expect([0, 1, 2].map((w) => rotate("GS", w))).toEqual(["GS", "GS", "GS"]);
  });
});

describe("isShift", () => {
  it("accepts only the three codes", () => {
    expect(isShift("SS") && isShift("MS") && isShift("GS")).toBe(true);
    expect(isShift("")).toBe(false);
    expect(isShift(null)).toBe(false);
    expect(isShift("XX")).toBe(false);
  });
});
