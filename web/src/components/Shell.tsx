import { useCallback, useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useLogout, useMe } from "../api/hooks";
import { CommandPalette } from "./CommandPalette";

const PLANNED: string[] = [];

const LINKS = [
  { to: "/employees", label: "Employees", needs: "people.view" },
  { to: "/roster", label: "Roster", needs: "roster.view" },
  { to: "/attendance", label: "Attendance", needs: "attendance.view" },
  { to: "/leave", label: "Leave", needs: "leave.view" },
  { to: "/payroll", label: "Payroll", needs: "payroll.view" },
  { to: "/settings/shifts", label: "Shifts", needs: "shifts.view" },
  { to: "/settings/attendance", label: "Attendance settings", needs: "attendance.view" },
  { to: "/settings/leave", label: "Leave settings", needs: "leave.view" },
  { to: "/settings/payroll", label: "Payroll settings", needs: "payroll.view" },
];

export function Shell() {
  const { data: me } = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const [palette, setPalette] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const signOut = useCallback(() => logout.mutate(undefined, { onSuccess: () => navigate("/login") }), [logout, navigate]);

  return (
    <div className="flex min-h-full">
      <nav aria-label="Main" className="hidden w-52 shrink-0 flex-col gap-1 border-r border-line bg-surface p-3 md:flex">
        <div className="px-2 pb-4 pt-1 text-lg font-bold tracking-tight">OrbitHR</div>
        {LINKS.filter((l) => me?.permissions.includes(l.needs)).map((l) => (
          <NavLink
            key={l.to}
            to={l.to}
            className={({ isActive }) =>
              `rounded-control px-2 py-1.5 text-sm font-medium ${isActive ? "bg-ink text-white" : "hover:bg-paper"}`
            }
          >
            {l.label}
          </NavLink>
        ))}
        {PLANNED.map((item) => (
          <span key={item} aria-disabled="true" title="Planned for a later phase" className="px-2 py-1.5 text-sm text-ink-soft/70">
            {item}
          </span>
        ))}
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-2.5">
          <div className="text-sm font-semibold md:hidden">OrbitHR</div>
          <button
            type="button"
            onClick={() => setPalette(true)}
            className="ml-auto flex w-full max-w-xs items-center justify-between rounded-control border border-line bg-paper px-3 py-1.5 text-left text-sm text-ink-soft md:ml-0"
          >
            Search or jump to
            <kbd className="rounded border border-line-strong bg-surface px-1.5 text-xs">Ctrl K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="hidden sm:inline text-ink-soft">{me?.tenant.name}</span>
            <span className="font-medium">{me?.username}</span>
            <button type="button" onClick={signOut} className="whitespace-nowrap rounded-control px-2 py-1 text-action hover:bg-paper">
              Sign out
            </button>
          </div>
        </header>
        <main className="min-w-0 flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} onSignOut={signOut} />
    </div>
  );
}
