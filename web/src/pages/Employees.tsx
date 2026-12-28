import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { buttonClass, ghostButtonClass } from "../components/Form";
import { downloadCsv } from "../lib/csv";
import { useMe, useOrgLists, usePeople } from "../api/hooks";
import type { Person } from "../api/types";
import { ShiftChip } from "../components/ShiftChip";
import {
  Avatar,
  PageHeader,
  Pagination,
  Pill,
  SearchBox,
  Select,
  tdClass,
  thClass,
} from "../components/ui";

const STATUS: Record<
  Person["status"],
  { label: string; tone: "good" | "warn" | "soft" }
> = {
  active: { label: "Active", tone: "good" },
  notice: { label: "On notice", tone: "warn" },
  exited: { label: "Exited", tone: "soft" },
};

function useDebounced<T>(value: T, ms: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

export function Employees() {
  const [params, setParams] = useSearchParams();
  // The URL holds the search so it survives reloads and the command palette can set it.
  const urlQuery = params.get("q") ?? "";
  const [text, setText] = useState(urlQuery);
  const search = useDebounced(urlQuery, 250);
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({
    plant: "",
    department: "",
    status: "",
    probation: "",
  });
  const { data, isPending, isError, error, isFetching, refetch } = usePeople(
    search,
    page,
    filters,
  );
  const { data: me } = useMe();
  const lists = useOrgLists(me?.permissions.includes("org.view") ?? false);
  const narrow =
    (key: keyof typeof filters) =>
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      setFilters({ ...filters, [key]: e.target.value });
      setPage(1);
    };
  const filtered = Object.values(filters).some(Boolean);

  useEffect(() => setText(urlQuery), [urlQuery]);
  useEffect(() => setPage(1), [search]);

  const onSearch = (value: string) => {
    setText(value);
    setParams(value ? { q: value } : {}, { replace: true });
  };

  const rows = data?.results ?? [];

  return (
    <div>
      <PageHeader
        title="People"
        count={data?.count}
        subtitle="Open a person for profile, documents, leave, attendance and pay."
        onRefresh={() => refetch()}
        actions={
          <>
            <button
              type="button"
              className={ghostButtonClass}
              disabled={rows.length === 0}
              onClick={() =>
                downloadCsv(
                  "people.csv",
                  [
                    "Employee code",
                    "Name",
                    "Plant",
                    "Department",
                    "Designation",
                    "Status",
                  ],
                  rows.map((p) => [
                    p.employee_code,
                    p.full_name,
                    p.current_job?.plant,
                    p.current_job?.department,
                    p.current_job?.designation,
                    p.status,
                  ]),
                )
              }
            >
              Export CSV
            </button>
            {me?.permissions.includes("people.manage") && (
              <Link to="/employees/new" className={buttonClass}>
                Add employee
              </Link>
            )}
          </>
        }
      />
      <SearchBox
        label="Search employees"
        placeholder="Search by name or employee code"
        value={text}
        onChange={onSearch}
      />
      <div className="mt-3 flex flex-wrap gap-2">
        <Select
          aria-label="Filter by plant"
          value={filters.plant}
          onChange={narrow("plant")}
        >
          <option value="">All plants</option>
          {(lists.plants ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Filter by department"
          value={filters.department}
          onChange={narrow("department")}
        >
          <option value="">All departments</option>
          {(lists.units ?? []).map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Filter by status"
          value={filters.status}
          onChange={narrow("status")}
        >
          <option value="">Any status</option>
          <option value="active">Active</option>
          <option value="notice">On notice</option>
          <option value="exited">Exited</option>
        </Select>
        <Select
          aria-label="Filter by probation"
          value={filters.probation}
          onChange={narrow("probation")}
        >
          <option value="">Probation or not</option>
          <option value="1">On probation</option>
        </Select>
      </div>

      <div className="mt-5 overflow-x-auto rounded-panel border border-line bg-surface">
        <table className="w-full min-w-[64rem] text-left text-sm">
          <thead className="bg-wash">
            <tr>
              <th className={thClass}>Name</th>
              <th className={thClass}>ID</th>
              <th className={thClass}>Plant</th>
              <th className={thClass}>Department</th>
              <th className={thClass}>Designation</th>
              <th className={thClass}>Shift</th>
              <th className={thClass}>Type</th>
              <th className={thClass}>Joined</th>
              <th className={thClass}>Status</th>
              <th className={thClass}>
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody aria-busy={isFetching}>
            {rows.map((p) => (
              <tr key={p.id} className="border-t border-line hover:bg-wash/70">
                <td className={`${tdClass} whitespace-nowrap`}>
                  <Link
                    to={`/employees/${p.id}`}
                    className="flex items-center gap-3 font-semibold hover:underline"
                  >
                    <Avatar name={p.full_name} photoOf={p.has_photo ? p.id : undefined} />
                    {p.full_name}
                  </Link>
                </td>
                <td
                  className={`${tdClass} whitespace-nowrap tabular-nums text-ink-soft`}
                >
                  {p.employee_code}
                </td>
                <td className={tdClass}>{p.current_job?.plant ?? "—"}</td>
                <td className={tdClass}>{p.current_job?.department ?? "—"}</td>
                <td className={tdClass}>{p.current_job?.designation ?? "—"}</td>
                <td className={tdClass}>
                  <ShiftChip shift={p.current_job?.shift} />
                </td>
                <td className={`${tdClass} whitespace-nowrap`}>
                  {p.workforce_type
                    ? p.workforce_type
                        .replace(/_/g, " ")
                        .replace(/^./, (c) => c.toUpperCase())
                    : "—"}
                </td>
                <td className={`${tdClass} whitespace-nowrap tabular-nums`}>
                  {p.joined_on
                    ? new Date(`${p.joined_on}T00:00:00`).toLocaleDateString(
                        "en-IN",
                        { day: "2-digit", month: "short", year: "numeric" },
                      )
                    : "—"}
                </td>
                <td className={tdClass}>
                  <Pill tone={STATUS[p.status].tone}>
                    {STATUS[p.status].label}
                  </Pill>
                </td>
                <td className={`${tdClass} text-right`}>
                  <Link
                    to={`/employees/${p.id}`}
                    aria-label={`Open ${p.full_name}`}
                    className="inline-grid size-9 place-items-center rounded-full border border-line hover:bg-wash"
                  >
                    <ChevronRight size={16} aria-hidden />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {isPending && (
          <p className="px-4 py-8 text-sm text-ink-soft">Loading employees</p>
        )}
        {isError && error instanceof ApiError && error.status === 403 && (
          <p role="alert" className="px-4 py-8 text-sm">
            You don't have permission to view employees. Ask your administrator
            to give you access.
          </p>
        )}
        {isError && !(error instanceof ApiError && error.status === 403) && (
          <div role="alert" className="px-4 py-8 text-sm">
            <p className="text-danger">
              Could not load employees. {error.message}
            </p>
            <button
              type="button"
              onClick={() => refetch()}
              className="mt-2 underline"
            >
              Try again
            </button>
          </div>
        )}
        {!isPending && !isError && rows.length === 0 && (
          <p className="px-4 py-8 text-sm text-ink-soft">
            {search
              ? `No employee matches “${search}”.`
              : filtered
                ? "No employee matches these filters."
                : "No employees yet. Add the first one through the API or run seed_demo."}
          </p>
        )}
      </div>

      {data && data.count > 0 && (
        <Pagination
          page={page}
          pageSize={50}
          total={data.count}
          onPage={setPage}
        />
      )}
    </div>
  );
}
