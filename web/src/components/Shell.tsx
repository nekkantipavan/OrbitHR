import { Bell, ChevronRight, KeyRound, LogOut, PanelLeft, Search } from "lucide-react";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useApprovals, useLogout, useMe } from "../api/hooks";
import { CommandPalette } from "./CommandPalette";
import { crumbsFor, NAV } from "./nav";
import { Avatar } from "./ui";

const isNarrow = () => typeof window !== "undefined" && window.innerWidth < 768;

export function Shell() {
  const { data: me } = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const location = useLocation();
  const [palette, setPalette] = useState(false);
  const [navOpen, setNavOpen] = useState(() => !isNarrow());
  const [menu, setMenu] = useState(false);
  const waiting = useApprovals().data?.count ?? 0;
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((open) => !open);
      }
      if (e.key === "Escape") setMenu(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (isNarrow()) setNavOpen(false);
    setMenu(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [menu]);

  const signOut = useCallback(() => logout.mutate(undefined, { onSuccess: () => navigate("/login") }), [logout, navigate]);
  const crumbs = crumbsFor(location.pathname);
  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((i) => (i.needs === "self" ? !!me?.person_id : me?.permissions.includes(i.needs))) })).filter((g) => g.items.length);

  return (
    <div className="flex min-h-full">
      {navOpen && <button type="button" aria-label="Close menu" className="fixed inset-0 z-30 bg-ink/30 md:hidden" onClick={() => setNavOpen(false)} />}
      <nav
        aria-label="Main"
        className={`${navOpen ? "flex" : "hidden"} fixed inset-y-0 left-0 z-40 w-64 shrink-0 flex-col overflow-y-auto border-r border-line bg-surface px-4 pb-6 pt-5 md:sticky md:top-0 md:z-auto md:h-screen`}
      >
        <div className="mb-4 flex items-center gap-2 px-3 text-lg font-bold tracking-tight">
          <span className="grid size-8 place-items-center rounded-full bg-ink text-sm text-white">O</span>
          OrbitHR
        </div>
        {groups.map((g) => (
          <div key={g.label} className="mt-5 first:mt-1">
            <p className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-ink-soft">{g.label}</p>
            <ul className="space-y-1">
              {g.items.map((l) => (
                <li key={l.to}>
                  <NavLink
                    to={l.to}
                    end={l.to === "/attendance" || l.to === "/payroll"}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-full px-4 py-2.5 text-sm font-medium ${
                        isActive ? "bg-ink text-white" : "text-ink hover:bg-wash"
                      }`
                    }
                  >
                    <l.icon size={16} aria-hidden />
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-surface/95 px-4 py-3 backdrop-blur md:px-6">
          <button
            type="button"
            aria-label={navOpen ? "Hide menu" : "Show menu"}
            aria-expanded={navOpen}
            onClick={() => setNavOpen((o) => !o)}
            className="grid size-9 place-items-center rounded-xl text-ink-soft hover:bg-wash hover:text-ink"
          >
            <PanelLeft size={18} aria-hidden />
          </button>
          <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm text-ink-soft sm:flex">
            {crumbs.map((c, i) => (
              <Fragment key={`${c.label}-${i}`}>
                {i > 0 && <ChevronRight size={14} aria-hidden />}
                {i === crumbs.length - 1 ? (
                  <span aria-current="page" className="truncate font-semibold text-ink">
                    {c.label}
                  </span>
                ) : c.to ? (
                  <Link to={c.to} className="hover:text-ink">
                    {c.label}
                  </Link>
                ) : (
                  <span>{c.label}</span>
                )}
              </Fragment>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              aria-label="Search or jump to"
              onClick={() => setPalette(true)}
              className="flex size-10 items-center justify-center gap-2 rounded-full border border-line-strong text-ink-soft hover:bg-wash md:w-auto md:px-4"
            >
              <Search size={16} aria-hidden />
              <span className="hidden text-sm md:inline">Search</span>
              <kbd className="hidden rounded-md border border-line-strong bg-wash px-1.5 text-xs md:inline">Ctrl K</kbd>
            </button>
            {waiting > 0 && (
              <Link to="/approvals" aria-label={`${waiting} waiting for your approval`} className="relative rounded-full border border-line-strong p-2 hover:bg-wash">
                <Bell size={16} aria-hidden />
                <span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-ink px-1 text-center text-[10px] font-semibold text-white">{waiting}</span>
              </Link>
            )}
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                aria-haspopup="menu"
                aria-expanded={menu}
                aria-label="Account menu"
                onClick={() => setMenu((o) => !o)}
                className="flex items-center gap-2 rounded-full border border-line-strong py-1 pl-1 pr-4 hover:bg-wash"
              >
                <span className="grid size-8 place-items-center rounded-full bg-ink text-xs font-semibold text-white">
                  {(me?.username ?? "?").slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden text-left leading-tight sm:block">
                  <span className="block text-xs font-semibold">{me?.username}</span>
                  <span className="block text-[11px] text-ink-soft">{me?.tenant.name}</span>
                </span>
              </button>
              {menu && (
                <div role="menu" className="absolute right-0 mt-2 w-56 rounded-2xl border border-line bg-surface p-2 shadow-lg">
                  <div className="flex items-center gap-3 px-3 py-2">
                    <Avatar name={me?.username ?? ""} size="sm" />
                    <div className="min-w-0 text-sm">
                      <p className="truncate font-semibold">{me?.username}</p>
                      <p className="truncate text-xs text-ink-soft">{me?.tenant.name}</p>
                    </div>
                  </div>
                  <Link to="/account" role="menuitem" onClick={() => setMenu(false)} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-wash">
                    <KeyRound size={15} aria-hidden />
                    Account and security
                  </Link>
                  <button type="button" role="menuitem" onClick={signOut} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-wash">
                    <LogOut size={15} aria-hidden />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="min-w-0 flex-1 p-4 md:p-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} onSignOut={signOut} />
    </div>
  );
}
