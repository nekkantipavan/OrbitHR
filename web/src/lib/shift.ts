export type ShiftCode = "SS" | "MS" | "GS";

export const SHIFTS: Record<ShiftCode, { label: string; name: string }> = {
  SS: { label: "SS", name: "Sun shift" },
  MS: { label: "MS", name: "Moon shift" },
  GS: { label: "GS", name: "General shift" },
};

export function isShift(value: string | null | undefined): value is ShiftCode {
  return value === "SS" || value === "MS" || value === "GS";
}

/** SS and MS swap each week; GS does not rotate (unconfirmed — see Change Log). */
export function rotate(shift: ShiftCode, weeksAhead: number): ShiftCode {
  if (shift === "GS") return "GS";
  const swap = weeksAhead % 2 !== 0;
  return swap ? (shift === "SS" ? "MS" : "SS") : shift;
}
