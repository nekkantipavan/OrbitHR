import { rotate, type ShiftCode } from "../lib/shift";
import { ShiftChip } from "./ShiftChip";

const CREWS: { name: string; start: ShiftCode }[] = [
  { name: "Crew A", start: "SS" },
  { name: "Crew B", start: "MS" },
  { name: "Crew C", start: "GS" },
];

/** A picture of the thing OrbitHR is built around: crews swapping Sun and Moon shift each week. */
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
                  <ShiftChip shift={rotate(crew.start, w)} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <figcaption className="mt-3 text-xs text-ink-soft">Example crews. Sun and Moon swap weekly.</figcaption>
    </figure>
  );
}
