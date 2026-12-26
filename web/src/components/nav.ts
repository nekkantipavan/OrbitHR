import {
  Banknote,
  CalendarDays,
  CalendarOff,
  Clock,
  Factory,
  LayoutDashboard,
  Network,
  PartyPopper,
  Settings2,
  ShieldCheck,
  Timer,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface NavItem { to: string; label: string; needs: string; icon: LucideIcon }
export interface NavGroup { label: string; items: NavItem[] }

/** The sidebar, grouped as in the reference. Items show only when the person holds the permission. */
export const NAV: NavGroup[] = [
  { label: "Overview", items: [{ to: "/dashboard", label: "Dashboard", needs: "people.view", icon: LayoutDashboard }] },
  {
    label: "People",
    items: [
      { to: "/employees", label: "People", needs: "people.view", icon: Users },
      { to: "/approvals", label: "Approvals", needs: "people.view", icon: ShieldCheck },
      { to: "/hiring", label: "Hiring", needs: "hiring.view", icon: Users },
      { to: "/training", label: "Training", needs: "training.view", icon: Network },
      { to: "/appraisal", label: "Appraisal", needs: "appraisal.view", icon: ShieldCheck },
      { to: "/letters", label: "Letters", needs: "letters.view", icon: CalendarDays },
      { to: "/analytics", label: "Analytics", needs: "people.view", icon: LayoutDashboard },
      { to: "/posh", label: "POSH", needs: "posh.manage", icon: ShieldCheck },
      { to: "/org-chart", label: "Org chart", needs: "people.view", icon: Network },
      { to: "/roster", label: "Roster", needs: "roster.view", icon: Network },
    ],
  },
  {
    label: "Time",
    items: [
      { to: "/leave", label: "Leave", needs: "leave.view", icon: CalendarOff },
      { to: "/holidays", label: "Holidays", needs: "leave.view", icon: PartyPopper },
      { to: "/attendance", label: "Attendance", needs: "attendance.view", icon: Clock },
      { to: "/attendance/overtime", label: "Overtime", needs: "attendance.view", icon: Timer },
    ],
  },
  {
    label: "Pay",
    items: [
      { to: "/payroll", label: "Payroll", needs: "payroll.view", icon: Banknote },
      { to: "/expenses", label: "Expenses", needs: "expenses.view", icon: Banknote },
      { to: "/payroll/reports", label: "Payroll reports", needs: "payroll.view", icon: Banknote },
    ],
  },
  {
    label: "Settings",
    items: [
      { to: "/settings/shifts", label: "Shifts", needs: "shifts.view", icon: Factory },
      { to: "/settings/attendance", label: "Attendance settings", needs: "attendance.view", icon: Settings2 },
      { to: "/settings/leave", label: "Leave settings", needs: "leave.view", icon: CalendarDays },
      { to: "/settings/payroll", label: "Payroll settings", needs: "payroll.view", icon: Settings2 },
      { to: "/settings/access", label: "Users and roles", needs: "access.manage", icon: ShieldCheck },
    ],
  },
];

const SECTION: Record<string, { group: string; label: string }> = {
  account: { group: "Account", label: "Account" },
  analytics: { group: "People", label: "Analytics" },
  hiring: { group: "People", label: "Hiring" },
  training: { group: "People", label: "Training" },
  appraisal: { group: "People", label: "Appraisal" },
  letters: { group: "People", label: "Letters" },
  posh: { group: "People", label: "POSH" },
  approvals: { group: "People", label: "Approvals" },
  expenses: { group: "Pay", label: "Expenses" },
  "org-chart": { group: "People", label: "Org chart" },
  dashboard: { group: "Overview", label: "Dashboard" },
  employees: { group: "People", label: "People" },
  roster: { group: "People", label: "Roster" },
  leave: { group: "Time", label: "Leave" },
  holidays: { group: "Time", label: "Holidays" },
  attendance: { group: "Time", label: "Attendance" },
  payroll: { group: "Pay", label: "Payroll" },
  settings: { group: "Settings", label: "Settings" },
};
const LEAF: Record<string, string> = {
  corrections: "Corrections",
  calendar: "Calendar",
  report: "Reports",
  reports: "Reports",
  overtime: "Overtime",
  payslips: "Payslip",
  shifts: "Shifts",
  attendance: "Attendance settings",
  leave: "Leave settings",
  payroll: "Payroll settings",
  access: "Users and roles",
};

export interface Crumb { label: string; to?: string }

/** Breadcrumbs from the address: Home > group > page > detail. */
export function crumbsFor(pathname: string): Crumb[] {
  const parts = pathname.split("/").filter(Boolean);
  const crumbs: Crumb[] = [{ label: "Home", to: "/dashboard" }];
  const section = SECTION[parts[0] ?? ""];
  if (!section) return crumbs;
  if (section.group !== section.label) crumbs.push({ label: section.group });
  if (parts[0] === "settings") {
    crumbs.push({ label: LEAF[parts[1] ?? ""] ?? "Settings" });
    return crumbs;
  }
  const rest = parts.slice(1);
  if (rest.length === 0) {
    crumbs.push({ label: section.label });
    return crumbs;
  }
  crumbs.push({ label: section.label, to: `/${parts[0]}` });
  const leaf = LEAF[rest[0] ?? ""];
  crumbs.push({ label: leaf ?? (parts[0] === "employees" ? "Profile" : parts[0] === "payroll" ? "Run" : "Details") });
  return crumbs;
}
