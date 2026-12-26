import { useState } from "react";
import { useCorrections, useDecideCorrection, useMe } from "../api/hooks";
import type { Correction } from "../api/types";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { buttonClass, FormError, ghostButtonClass, inputClass } from "../components/Form";
import { PageHeader, Select } from "../components/ui";
import { clock } from "../lib/attendance";

const STATES = [
  { value: "pending", label: "Waiting for a decision" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "", label: "All" },
];

export function Corrections() {
  const { data: me } = useMe();
  const [status, setStatus] = useState("pending");
  const list = useCorrections(status);
  const canDecide = me?.permissions.includes("attendance.approve") ?? false;

  if (list.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view attendance.
      </p>
    );
  return (
    <div>
      <PageHeader title="Attendance" subtitle="Mark and review the day, see each person's month, and run reports by date range." onRefresh={() => list.refetch()} />
      <AttendanceTabs />
      <div className="mb-4">
        <Select aria-label="Show" value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </Select>
      </div>
      {list.data?.length === 0 && <p className="text-sm text-ink-soft">No corrections here.</p>}
      <ul className="max-w-4xl space-y-3">
        {list.data?.map((c) => (
          <CorrectionCard key={c.id} item={c} canDecide={canDecide} mine={c.requested_by_id === me?.id} />
        ))}
      </ul>
    </div>
  );
}

function CorrectionCard({ item, canDecide, mine }: { item: Correction; canDecide: boolean; mine: boolean }) {
  const decide = useDecideCorrection();
  const [note, setNote] = useState("");
  return (
    <li className="rounded-panel border border-line bg-surface p-5 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <span className="font-semibold">{item.person.name}</span>{" "}
          <span className="text-ink-soft">{item.person.employee_code}</span>
        </div>
        <span className="tabular-nums text-ink-soft">{item.date}</span>
      </div>
      <p className="mt-1 tabular-nums">
        {clock(item.requested_in)} to {clock(item.requested_out)}
      </p>
      <p className="mt-1">{item.reason}</p>
      {item.status !== "pending" && (
        <p className="mt-2 text-ink-soft">
          {item.status === "approved" ? "Approved" : "Rejected"}
          {item.decision_note ? `: ${item.decision_note}` : "."}
        </p>
      )}
      {item.status === "pending" && canDecide && (
        <div className="mt-3">
          {mine ? (
            <p className="text-ink-soft">You raised this request, so someone else has to decide it.</p>
          ) : (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-56 flex-1 text-sm font-medium">
                Note (optional)
                <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <button
                type="button"
                className={buttonClass}
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: item.id, decision: "approve", note })}
              >
                Approve
              </button>
              <button
                type="button"
                className={ghostButtonClass}
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: item.id, decision: "reject", note })}
              >
                Reject
              </button>
            </div>
          )}
          <FormError message={decide.error instanceof Error ? decide.error.message : undefined} />
        </div>
      )}
    </li>
  );
}
