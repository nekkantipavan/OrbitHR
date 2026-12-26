import { NavLink } from "react-router-dom";

const TABS = [
  { to: "/attendance", label: "Daily", end: true },
  { to: "/attendance/corrections", label: "Corrections", end: false },
  { to: "/attendance/overtime", label: "Overtime", end: false },
];

export function AttendanceTabs() {
  return (
    <nav aria-label="Attendance sections" className="flex gap-1 border-b border-line">
      {TABS.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) =>
            `-mb-px border-b-2 px-3 py-2 text-sm font-medium ${isActive ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"}`
          }
        >
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}
