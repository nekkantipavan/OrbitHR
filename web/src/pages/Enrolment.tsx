import { Fingerprint, UserCheck, UserX, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAddBadge, useEnrolment } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { ExportCsv } from "../components/ExportCsv";
import { buttonClass, inputClass } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import {
  PageHeader,
  Pill,
  SearchBox,
  Select,
  StatCard,
  Tabs,
} from "../components/ui";

/** Who at a plant has a card, fingerprint or QR id on file, so their punches count. */
export function Enrolment() {
  const { plant, setPlant, plants } = usePlantChoice();
  const data = useEnrolment(plant);
  const [tab, setTab] = useState<"all" | "none">("none");
  const [find, setFind] = useState("");
  const rows = data.data?.rows ?? [];
  const t = data.data?.totals;
  const needle = find.trim().toLowerCase();
  const shown = rows.filter(
    (r) =>
      (tab === "all" || r.badge_ids.length === 0) &&
      (!needle ||
        `${r.person.employee_code} ${r.person.name}`
          .toLowerCase()
          .includes(needle)),
  );
  return (
    <div>
      <PageHeader
        title="Attendance"
        subtitle="Mark and review the day, see each person's month, and run reports by date range."
        onRefresh={() => data.refetch()}
      />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <Select
          aria-label="Plant"
          value={plant}
          onChange={(e) => setPlant(e.target.value)}
        >
          {plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
      </div>
      {t && (
        <div className="mb-5 grid gap-4 sm:grid-cols-3">
          <StatCard
            index={1}
            icon={Users}
            title="Staff"
            hint="Employed at this plant today"
            tint="blue"
            value={t.staff}
            unit="people"
            footer={data.data?.plant.name}
          />
          <StatCard
            index={2}
            icon={UserCheck}
            title="Enrolled"
            hint="At least one active card, fingerprint or QR id"
            tint="mint"
            value={t.enrolled}
            unit="people"
            tag={`${t.staff ? Math.round((t.enrolled / t.staff) * 100) : 0}%`}
            footer="Punches count"
          />
          <StatCard
            index={3}
            icon={UserX}
            title="Not enrolled"
            hint="No active id on file"
            tint="sand"
            value={t.not_enrolled}
            unit="people"
            tag={t.not_enrolled ? "Add ids" : "Clear"}
            tone={t.not_enrolled ? "bad" : "good"}
            footer="Their punches will not match"
          />
        </div>
      )}
      <Tabs
        tabs={[
          { key: "none", label: "Not enrolled", count: t?.not_enrolled },
          { key: "all", label: "Everyone", count: t?.staff },
        ]}
        active={tab}
        onChange={setTab}
      />
      <div className="my-3 max-w-sm">
        <SearchBox
          value={find}
          onChange={setFind}
          placeholder="Search staff"
          label="Search staff"
        />
      </div>
      <ExportCsv
        name="enrolment"
        header={["Employee code", "Name", "Ids on file"]}
        rows={shown.map((r) => [
          r.person.employee_code,
          r.person.name,
          r.badge_ids.join(" "),
        ])}
      />
      {data.data && shown.length === 0 && (
        <p className="text-sm text-ink-soft">
          {tab === "none" ? "Everyone has an id on file." : "No staff."}
        </p>
      )}
      <ul className="divide-y divide-line rounded-panel border border-line bg-surface px-4 text-sm">
        {shown.map((r) => (
          <EnrolRow key={r.person.id} row={r} />
        ))}
      </ul>
    </div>
  );
}

function EnrolRow({
  row,
}: {
  row: NonNullable<ReturnType<typeof useEnrolment>["data"]>["rows"][number];
}) {
  const add = useAddBadge(row.person.id);
  const [id, setId] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    if (id.trim()) add.mutate(id.trim(), { onSuccess: () => setId("") });
  }
  const message =
    add.error instanceof ApiError
      ? Object.values(add.error.fields)[0] || add.error.message
      : add.error?.message;
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <span>
        <Link
          to={`/employees/${row.person.id}`}
          className="font-medium hover:underline"
        >
          {row.person.employee_code} {row.person.name}
        </Link>
        <span className="mt-1 flex flex-wrap items-center gap-1.5">
          {row.badge_ids.length === 0 ? (
            <Pill tone="warn">Not enrolled</Pill>
          ) : (
            row.badge_ids.map((b) => (
              <Pill key={b} tone="good">
                <Fingerprint className="mr-1 inline size-3" aria-hidden />
                {b}
              </Pill>
            ))
          )}
        </span>
      </span>
      <form onSubmit={submit} className="flex items-start gap-2" noValidate>
        <label className="sr-only" htmlFor={`badge-${row.person.id}`}>
          Id for {row.person.name}
        </label>
        <input
          id={`badge-${row.person.id}`}
          className={`${inputClass} w-40`}
          value={id}
          maxLength={40}
          placeholder="Card or device id"
          onChange={(e) => setId(e.target.value)}
        />
        <button
          type="submit"
          className={buttonClass}
          disabled={add.isPending || !id.trim()}
        >
          Add<span className="sr-only"> id for {row.person.name}</span>
        </button>
      </form>
      {message && (
        <p role="alert" className="w-full text-sm text-danger">
          {message}
        </p>
      )}
    </li>
  );
}
