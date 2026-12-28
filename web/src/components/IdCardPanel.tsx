import { useBadges, useMe } from "../api/hooks";
import type { Person } from "../api/types";
import { buttonClass } from "./Form";
import { Avatar } from "./ui";

/** A printable ID card. The number on it is the active badge, the same one the punch devices read. */
export function IdCardPanel({ person }: { person: Person }) {
  const { data: me } = useMe();
  const badges = useBadges(person.id, !!me?.permissions.includes("attendance.view"));
  const active = (badges.data ?? []).find((b) => b.is_active);
  const job = person.current_job;
  return (
    <section className="py-2">
      <div className="mb-4 flex items-center justify-between print:hidden">
        <p className="text-sm text-ink-soft">
          {active ? "The card number is the active badge." : "No active badge yet. Add one under Attendance so punches can match this person."}
        </p>
        <button type="button" className={buttonClass} onClick={() => window.print()}>
          Print card
        </button>
      </div>
      <div aria-label="ID card" className="w-80 rounded-panel border border-line bg-surface p-5 print:border-black">
        <p className="text-xs text-ink-soft">{me?.tenant.name}</p>
        <div className="mt-4 flex items-center gap-4">
          <Avatar name={person.full_name} size="lg" photoOf={person.has_photo ? person.id : undefined} />
          <div className="min-w-0">
            <p className="text-lg font-semibold leading-tight">{person.full_name}</p>
            <p className="text-sm text-ink-soft">{job?.designation ?? "No designation"}</p>
          </div>
        </div>
        <dl className="mt-5 grid grid-cols-2 gap-y-2 text-sm">
          <dt className="text-ink-soft">Employee ID</dt>
          <dd className="font-medium">{person.employee_code}</dd>
          <dt className="text-ink-soft">Plant</dt>
          <dd>{job?.plant ?? "—"}</dd>
          <dt className="text-ink-soft">Department</dt>
          <dd>{job?.department ?? "—"}</dd>
          <dt className="text-ink-soft">Card number</dt>
          <dd className="font-mono">{active?.badge_id ?? "—"}</dd>
        </dl>
      </div>
    </section>
  );
}
