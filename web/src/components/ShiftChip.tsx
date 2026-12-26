import { isShift, SHIFTS, type ShiftCode } from "../lib/shift";

const STYLE: Record<ShiftCode, string> = {
  SS: "bg-shift-ss-bg text-[#7a5600]",
  MS: "bg-shift-ms-bg text-shift-ms",
  GS: "bg-shift-gs-bg text-[#17635a]",
};

function Glyph({ shift }: { shift: ShiftCode }) {
  const common = { width: 12, height: 12, viewBox: "0 0 12 12", "aria-hidden": true } as const;
  if (shift === "SS")
    return (
      <svg {...common} fill="currentColor">
        <circle cx="6" cy="6" r="2.6" />
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <rect key={a} x="5.5" y="0" width="1" height="2" transform={`rotate(${a} 6 6)`} />
        ))}
      </svg>
    );
  if (shift === "MS")
    return (
      <svg {...common} fill="currentColor">
        <path d="M9.6 7.6A4.4 4.4 0 0 1 4.4 2.4a4.4 4.4 0 1 0 5.2 5.2Z" />
      </svg>
    );
  return (
    <svg {...common} fill="none" stroke="currentColor" strokeWidth="1.5">
      <rect x="1.5" y="1.5" width="9" height="9" rx="1.5" />
      <path d="M1.5 6h9" />
    </svg>
  );
}

export function ShiftChip({ shift, withName = false }: { shift: string | null | undefined; withName?: boolean }) {
  if (!isShift(shift)) return <span className="text-ink-soft">Not set</span>;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-control px-2 py-0.5 text-xs font-semibold ${STYLE[shift]}`}
      title={SHIFTS[shift].name}
    >
      <Glyph shift={shift} />
      {withName ? SHIFTS[shift].name : SHIFTS[shift].label}
    </span>
  );
}
