import { useQuery } from "@tanstack/react-query";
import {
  Banknote,
  Briefcase,
  CalendarOff,
  Clock,
  UserPlus,
  Users,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import {
  useDaily,
  useLeaveRequests,
  useMe,
  usePayrollRuns,
  usePeople,
} from "../api/hooks";
import { CheckInCard } from "../components/CheckInCard";
import { usePlantChoice } from "../components/PlantSelect";
import { Avatar, PageHeader, Pill, Select, StatCard } from "../components/ui";
import { STATUS_LABEL } from "../lib/attendance";
import { monthName } from "../lib/money";
import { isoDate } from "../lib/shift";

/** Bar colours per status. The label and count are always printed next to the colour. */
const BAR: Record<string, string> = {
  present: "bg-emerald-500",
  half_day: "bg-amber-400",
  absent: "bg-red-500",
  missing_punch: "bg-orange-500",
  leave: "bg-sky-500",
  holiday: "bg-violet-500",
  off: "bg-slate-300",
  not_processed: "bg-line-strong",
};
const ORDER = [
  "present",
  "half_day",
  "absent",
  "missing_punch",
  "leave",
  "holiday",
  "off",
  "not_processed",
];

export function Dashboard() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const today = isoDate(new Date());
  const { plant, setPlant, plants } = usePlantChoice();
  const people = usePeople("", 1);
  const daily = useDaily(can("attendance.view") ? plant : "", today);
  const pending = useLeaveRequests("pending");
  const approved = useLeaveRequests("approved");
  const runs = usePayrollRuns();
  const figures = useQuery({
    queryKey: ["analytics"],
    enabled: can("people.view"),
    queryFn: () =>
      api<{
        monthly?: { month: string; joined: number; left: number }[];
        by_department?: { name: string; count: number }[];
        open_positions?: number | null;
      }>("/analytics"),
  });
  const thisMonth = figures.data?.monthly?.at(-1);
  const monthly = figures.data?.monthly ?? [];
  const anyMovement = monthly.some((m) => m.joined || m.left);
  const peak = Math.max(1, ...monthly.flatMap((m) => [m.joined, m.left]));
  const departments = (figures.data?.by_department ?? []).slice(0, 6);
  const biggest = Math.max(1, ...departments.map((d) => d.count));
  const openPositions = figures.data?.open_positions;

  const summary = daily.data?.summary ?? {};
  const counted = ORDER.map((k) => ({ key: k, n: summary[k] ?? 0 })).filter(
    (x) => x.n > 0,
  );
  const total = counted.reduce((a, x) => a + x.n, 0);
  const present = (summary.present ?? 0) + (summary.half_day ?? 0);
  const outToday = (approved.data ?? []).filter(
    (r) => r.start_date <= today && r.end_date >= today,
  );
  const latestRun = runs.data?.[0];

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle={new Date().toLocaleDateString("en-IN", {
          weekday: "long",
          day: "numeric",
          month: "long",
          year: "numeric",
        })}
        actions={
          can("attendance.view") && plants.length > 1 ? (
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
          ) : undefined
        }
      />
      {me?.person_id && <CheckInCard />}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          index={1}
          icon={Users}
          title="People"
          hint="On the books"
          tint="blue"
          value={people.data?.count ?? "–"}
          footer="Active and past employees"
          tag="All plants"
        />
        {can("attendance.view") && (
          <StatCard
            index={2}
            icon={Clock}
            title="At work today"
            hint={daily.data?.plant.name}
            tint="mint"
            value={daily.data ? present : "–"}
            unit={daily.data ? `of ${total}` : undefined}
            tag={summary.not_processed ? "Not worked out" : "Today"}
            footer={`${summary.absent ?? 0} absent · ${summary.missing_punch ?? 0} missing punch`}
            tone={
              (summary.absent ?? 0) > (summary.present ?? 0) ? "bad" : "good"
            }
          />
        )}
        {can("leave.view") && (
          <StatCard
            index={3}
            icon={CalendarOff}
            title="Leave waiting"
            hint="Needs a decision"
            tint="sand"
            value={pending.data?.length ?? "–"}
            tag={`${outToday.length} out today`}
            footer={
              <Link className="underline" to="/leave">
                Open leave
              </Link>
            }
            tone="neutral"
          />
        )}
        {thisMonth && (
          <StatCard
            index={5}
            icon={UserPlus}
            title="Joined this month"
            hint="Movement"
            tint="blue"
            value={thisMonth.joined}
            tag={`${thisMonth.left} left`}
            footer={
              <Link className="underline" to="/analytics">
                Open analytics
              </Link>
            }
            tone="neutral"
          />
        )}
        {typeof openPositions === "number" && (
          <StatCard
            index={6}
            icon={Briefcase}
            title="Open positions"
            hint="Hiring"
            tint="mint"
            value={openPositions}
            footer={
              <Link className="underline" to="/hiring">
                Open hiring
              </Link>
            }
            tone="neutral"
          />
        )}
        {can("payroll.view") && (
          <StatCard
            index={4}
            icon={Banknote}
            title="Payroll"
            hint={
              latestRun
                ? `${monthName(latestRun.month, latestRun.year)} · ${latestRun.plant.name}`
                : "No run yet"
            }
            tint="lilac"
            value={
              latestRun
                ? latestRun.status === "approved"
                  ? "Approved"
                  : "Draft"
                : "–"
            }
            tag={
              latestRun?.summary.payslips !== undefined
                ? `${latestRun.summary.payslips} payslips`
                : undefined
            }
            footer={
              <Link
                className="underline"
                to={latestRun ? `/payroll/${latestRun.id}` : "/payroll"}
              >
                Open payroll
              </Link>
            }
          />
        )}
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        {can("attendance.view") && (
          <section
            aria-label="Today's attendance"
            className="rounded-panel border border-line p-5"
          >
            <h2 className="text-base font-semibold">Today's attendance</h2>
            <p className="text-sm text-ink-soft">
              {daily.data?.plant.name ?? "Pick a plant"} · by status
            </p>
            {total === 0 ? (
              <p className="mt-6 text-sm text-ink-soft">
                Nothing has been worked out for today yet. Open Attendance and
                choose “Work out this day”.
              </p>
            ) : (
              <>
                <div
                  role="img"
                  aria-label="Attendance today by status"
                  className="mt-5 flex h-4 overflow-hidden rounded-full bg-wash"
                >
                  {counted.map((x) => (
                    <span
                      key={x.key}
                      className={BAR[x.key]}
                      style={{ width: `${(x.n / total) * 100}%` }}
                      title={`${STATUS_LABEL[x.key]}: ${x.n}`}
                    />
                  ))}
                </div>
                <ul className="mt-4 grid gap-2 sm:grid-cols-2">
                  {counted.map((x) => (
                    <li
                      key={x.key}
                      className="flex items-center justify-between rounded-xl bg-wash px-3 py-2 text-sm"
                    >
                      <span className="flex items-center gap-2">
                        <span
                          aria-hidden
                          className={`size-2.5 rounded-full ${BAR[x.key]}`}
                        />
                        {STATUS_LABEL[x.key]}
                      </span>
                      <span className="font-semibold tabular-nums">{x.n}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        )}
        {can("leave.view") && (
          <section
            aria-label="Waiting for a decision"
            className="rounded-panel border border-line p-5"
          >
            <h2 className="text-base font-semibold">Waiting for a decision</h2>
            <p className="text-sm text-ink-soft">
              Leave requests that are still open
            </p>
            {(pending.data?.length ?? 0) === 0 ? (
              <p className="mt-6 text-sm text-ink-soft">Nothing is waiting.</p>
            ) : (
              <ul className="mt-3 divide-y divide-line">
                {pending.data?.slice(0, 5).map((r) => (
                  <li
                    key={r.id}
                    className="flex items-center gap-3 py-3 text-sm"
                  >
                    <Avatar name={r.person.name} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold">{r.person.name}</p>
                      <p className="truncate text-ink-soft">
                        {r.leave_type.name} · {r.start_date}
                        {r.end_date !== r.start_date ? ` to ${r.end_date}` : ""}
                      </p>
                    </div>
                    <Pill tone="warn">Waiting</Pill>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>

      {can("people.view") && monthly.length > 0 && (
        <div className="mt-5 grid gap-5 lg:grid-cols-2">
          <section
            aria-label="Joined and left"
            className="rounded-panel border border-line p-5"
          >
            <h2 className="text-base font-semibold">Joined and left</h2>
            <p className="text-sm text-ink-soft">
              People by month, last {monthly.length} months
            </p>
            {!anyMovement && (
              <p className="mt-6 text-sm text-ink-soft">
                No one joined or left in these months.
              </p>
            )}
            <div
              role="img"
              aria-label={`Joined and left by month: ${monthly.map((m) => `${m.month} ${m.joined} joined ${m.left} left`).join(", ")}`}
              className={`mt-5 flex h-36 items-end gap-3 ${anyMovement ? "" : "hidden"}`}
            >
              {monthly.map((m) => (
                <div
                  key={m.month}
                  className="flex flex-1 flex-col items-center gap-1"
                >
                  <div className="flex h-28 w-full items-end justify-center gap-1">
                    <span
                      className="w-3 rounded-t bg-emerald-500"
                      style={{
                        height: `${(m.joined / peak) * 100}%`,
                        minHeight: m.joined ? 4 : 0,
                      }}
                      title={`${m.month}: ${m.joined} joined`}
                    />
                    <span
                      className="w-3 rounded-t bg-rose-400"
                      style={{
                        height: `${(m.left / peak) * 100}%`,
                        minHeight: m.left ? 4 : 0,
                      }}
                      title={`${m.month}: ${m.left} left`}
                    />
                  </div>
                  <span className="text-xs text-ink-soft">
                    {new Date(`${m.month}-01T00:00:00`).toLocaleDateString(
                      "en-IN",
                      { month: "short" },
                    )}
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-3 flex gap-4 text-xs text-ink-soft">
              <span className="flex items-center gap-1.5">
                <span
                  aria-hidden
                  className="size-2.5 rounded-full bg-emerald-500"
                />
                Joined
              </span>
              <span className="flex items-center gap-1.5">
                <span
                  aria-hidden
                  className="size-2.5 rounded-full bg-rose-400"
                />
                Left
              </span>
            </p>
          </section>
          {departments.length > 0 && (
            <section
              aria-label="People by department"
              className="rounded-panel border border-line p-5"
            >
              <h2 className="text-base font-semibold">People by department</h2>
              <p className="text-sm text-ink-soft">
                Largest departments, working today
              </p>
              <ul className="mt-4 space-y-3">
                {departments.map((d) => (
                  <li key={d.name} className="text-sm">
                    <div className="mb-1 flex justify-between">
                      <span>{d.name}</span>
                      <span className="font-semibold tabular-nums">
                        {d.count}
                      </span>
                    </div>
                    <div aria-hidden className="h-2 rounded-full bg-wash">
                      <div
                        className="h-2 rounded-full bg-sky-500"
                        style={{ width: `${(d.count / biggest) * 100}%` }}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
