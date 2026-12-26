import { ShiftChip } from "./ShiftChip";

// An illustration for the sign-in page, not company data.
const SUN = { id: "a", code: "SS", name: "Sun shift", colour: "#e0a100" };
const MOON = { id: "b", code: "MS", name: "Moon shift", colour: "#4a4fc4" };
const GENERAL = { id: "c", code: "GS", name: "General shift", colour: "#23857a" };
const CREWS = [
  { name: "Crew A", plan: [SUN, MOON] },
  { name: "Crew B", plan: [MOON, SUN] },
  { name: "Crew C", plan: [GENERAL] },
];

/** A picture of the thing OrbitHR is built around: crews swapping shifts each week. */
export function RotaStrip() {
  const weeks = [0, 1, 2, 3];
  return (
    <figure aria-label="Example of weekly shift rotation">
      <table className="w-full border-separate border-spacing-y-2 text-sm">
        <thead>
          <tr className="text-left text-xs text-ink-soft">
            <th className="font-medium" />
            {weeks.map((w) => (
              <th key={w} className="font-medium">
                Week {w + 1}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {CREWS.map((crew) => (
            <tr key={crew.name}>
              <th className="pr-3 text-left font-medium">{crew.name}</th>
              {weeks.map((w) => (
                <td key={w}>
                  <ShiftChip shift={crew.plan[w % crew.plan.length]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <figcaption className="mt-3 text-xs text-ink-soft">Example crews. Each company sets up its own shifts and rotations.</figcaption>
    </figure>
  );
}
