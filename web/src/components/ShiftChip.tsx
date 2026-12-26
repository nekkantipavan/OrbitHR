import { chipColours, type ShiftRef } from "../lib/shift";

export function ShiftChip({ shift, withName = false }: { shift: ShiftRef | null | undefined; withName?: boolean }) {
  if (!shift) return <span className="text-ink-soft">Not set</span>;
  return (
    <span
      className="inline-flex items-center rounded-control px-2 py-0.5 text-xs font-semibold"
      style={chipColours(shift.colour)}
      title={shift.name ?? shift.code}
    >
      {withName && shift.name ? shift.name : shift.code}
    </span>
  );
}
