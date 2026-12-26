/** What the app needs to draw a shift. Shifts are company data: nothing here names a particular shift. */
export interface ShiftRef {
  id: string;
  code: string;
  name?: string;
  colour: string;
}

/** A soft tint of the shift's colour for the chip background, and a darker shade of it for the text. */
export function chipColours(hex: string): { background: string; color: string } {
  const n = /^#[0-9a-f]{6}$/i.test(hex) ? hex : "#5b6b78";
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(n.slice(i, i + 2), 16));
  const dark = (v: number) => Math.round(v * 0.55);
  return { background: `rgba(${r}, ${g}, ${b}, 0.16)`, color: `rgb(${dark(r)}, ${dark(g)}, ${dark(b)})` };
}

const pad = (n: number) => String(n).padStart(2, "0");
export const isoDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** The Monday on or before an ISO date (weeks run Monday to Sunday, as on the server). */
export function weekStart(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return isoDate(d);
}

export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  return isoDate(d);
}

export const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
