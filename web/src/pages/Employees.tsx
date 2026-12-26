import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { usePeople } from "../api/hooks";
import type { Person } from "../api/types";
import { ShiftChip } from "../components/ShiftChip";

const STATUS: Record<Person["status"], string> = { active: "Active", notice: "On notice", exited: "Exited" };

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
  const { data, isPending, isError, error, isFetching, refetch } = usePeople(search, page);

  useEffect(() => setText(urlQuery), [urlQuery]);
  useEffect(() => setPage(1), [search]);

  const onSearch = (value: string) => {
    setText(value);
    setParams(value ? { q: value } : {}, { replace: true });
  };

  const rows = data?.results ?? [];
  const pages = data ? Math.max(1, Math.ceil(data.count / 50)) : 1;

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-xl font-bold tracking-tight">Employees</h1>
        <label className="w-full max-w-xs text-sm font-medium sm:w-auto">
          <span className="sr-only">Search employees</span>
          <input
            type="search"
            value={text}
            onChange={(e) => onSearch(e.target.value)}
            placeholder="Name or employee code"
            className="w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-sm sm:w-72"
          />
        </label>
      </div>

      <div className="mt-4 overflow-x-auto rounded-panel border border-line bg-surface">
        <table className="w-full min-w-[44rem] text-left text-sm">
          <thead className="border-b border-line text-xs text-ink-soft">
            <tr>
              <th className="px-4 py-2.5 font-medium">Code</th>
              <th className="px-4 py-2.5 font-medium">Name</th>
              <th className="px-4 py-2.5 font-medium">Designation</th>
              <th className="px-4 py-2.5 font-medium">Plant and department</th>
              <th className="px-4 py-2.5 font-medium">Shift</th>
              <th className="px-4 py-2.5 font-medium">Status</th>
            </tr>
          </thead>
          <tbody aria-busy={isFetching}>
            {rows.map((p) => (
              <tr key={p.id} className="border-b border-line last:border-0 hover:bg-paper/60">
                <td className="whitespace-nowrap px-4 py-2.5 tabular-nums text-ink-soft">{p.employee_code}</td>
                <td className="whitespace-nowrap px-4 py-2.5 font-medium">
                  <Link to={`/employees/${p.id}`} className="text-action hover:underline">
                    {p.full_name}
                  </Link>
                </td>
                <td className="px-4 py-2.5">{p.current_job?.designation ?? "—"}</td>
                <td className="px-4 py-2.5">
                  {p.current_job ? [p.current_job.plant, p.current_job.department].filter(Boolean).join(" · ") : "—"}
                </td>
                <td className="px-4 py-2.5">
                  <ShiftChip shift={p.current_job?.default_shift} />
                </td>
                <td className="px-4 py-2.5">{STATUS[p.status]}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {isPending && <p className="px-4 py-8 text-sm text-ink-soft">Loading employees</p>}
        {isError && error instanceof ApiError && error.status === 403 && (
          <p role="alert" className="px-4 py-8 text-sm">
            You don't have permission to view employees. Ask your administrator to give you access.
          </p>
        )}
        {isError && !(error instanceof ApiError && error.status === 403) && (
          <div role="alert" className="px-4 py-8 text-sm">
            <p className="text-danger">Could not load employees. {error.message}</p>
            <button type="button" onClick={() => refetch()} className="mt-2 text-action underline">
              Try again
            </button>
          </div>
        )}
        {!isPending && !isError && rows.length === 0 && (
          <p className="px-4 py-8 text-sm text-ink-soft">
            {search ? `No employee matches “${search}”.` : "No employees yet. Add the first one through the API or run seed_demo."}
          </p>
        )}
      </div>

      {data && data.count > 0 && (
        <div className="mt-3 flex items-center justify-between text-sm text-ink-soft">
          <span>
            {data.count} {data.count === 1 ? "employee" : "employees"}
          </span>
          <div className="flex items-center gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded-control border border-line-strong bg-surface px-3 py-1 disabled:opacity-40">
              Previous
            </button>
            <span>
              Page {page} of {pages}
            </span>
            <button type="button" disabled={!data.next} onClick={() => setPage((p) => p + 1)} className="rounded-control border border-line-strong bg-surface px-3 py-1 disabled:opacity-40">
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
