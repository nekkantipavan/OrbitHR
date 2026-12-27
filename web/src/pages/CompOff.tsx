import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useLeaveTypes, useMe } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { buttonClass, FormError, inputClass } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import { PageHeader, Select } from "../components/ui";
import { isoDate } from "../lib/shift";

type Row = { person: { id: string; employee_code: string; name: string }; date: string; days: string; granted: boolean };

/** Days worked on a day off or a holiday, and comp-off for them. */
export function CompOffPage() {
  const { data: me } = useMe();
  const canGrant = me?.permissions.includes("leave.approve") ?? false;
  const { plant, setPlant, plants } = usePlantChoice();
  const [month, setMonth] = useState(() => isoDate(new Date()).slice(0, 7));
  const [type, setType] = useState("");
  const types = useLeaveTypes();
  const choices = (types.data ?? []).filter((t) => t.is_active && t.annual_days !== null);
  const [y, m] = month.split("-").map(Number);
  const end = `${month}-${String(new Date(y!, m!, 0).getDate()).padStart(2, "0")}`;
  const client = useQueryClient();
  const rows = useQuery({
    queryKey: ["comp-off", plant, month],
    enabled: Boolean(plant),
    queryFn: () => api<Row[]>(`/attendance/comp-off?plant=${plant}&from=${month}-01&to=${end}`),
  });
  const grant = useMutation({
    mutationFn: (r: Row) => api("/attendance/comp-off", { method: "POST", body: { person: r.person.id, date: r.date, leave_type: type } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["comp-off"] }),
  });
  return (
    <div>
      <PageHeader title="Attendance" subtitle="People who worked on a day off or a holiday. Comp-off adds to their leave balance." />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <Select aria-label="Plant" value={plant} onChange={(e) => setPlant(e.target.value)}>
          {plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <input aria-label="Month" type="month" className={`${inputClass} w-auto`} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        {canGrant && (
          <Select aria-label="Add to leave type" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">Add to which leave type?</option>
            {choices.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </Select>
        )}
      </div>
      <FormError message={rows.error?.message ?? grant.error?.message} />
      {rows.data?.length === 0 && <p className="text-sm text-ink-soft">Nobody worked a day off or a holiday this month.</p>}
      <ul className="divide-y divide-line text-sm">
        {(rows.data ?? []).map((r) => (
          <li key={`${r.person.id}-${r.date}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
            <span className="font-medium">
              {r.person.employee_code} {r.person.name}
            </span>
            <span className="text-ink-soft">
              {r.date}, {r.days} day
            </span>
            <span className="ml-auto">
              {r.granted ? (
                <span className="text-ink-soft">Given</span>
              ) : (
                canGrant && (
                  <button type="button" className={buttonClass} disabled={!type || grant.isPending} onClick={() => grant.mutate(r)}>
                    Give comp-off
                  </button>
                )
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
