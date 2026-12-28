import {
  Banknote,
  Bell,
  Laptop,
  ListChecks,
  BarChart3,
  CheckSquare,
  FileText,
  LifeBuoy,
  Megaphone,
  GraduationCap,
  PieChart,
  Receipt,
  ShieldAlert,
  Star,
  UserPlus,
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
  {
    label: "Overview",
    items: [
      { to: "/dashboard", label: "Dashboard", needs: "people.view", icon: LayoutDashboard },
      { to: "/approvals", label: "Approvals", needs: "people.view", icon: CheckSquare },
      { to: "/analytics", label: "Analytics", needs: "people.view", icon: BarChart3 },
    ],
  },
  {
    label: "People",
    items: [
      { to: "/employees", label: "People", needs: "people.view", icon: Users },
      { to: "/org-chart", label: "Org chart", needs: "people.view", icon: Network },
      { to: "/resignation", label: "Resign", needs: "self", icon: FileText },
      { to: "/resignations", label: "Resignations", needs: "people.manage", icon: FileText },
      { to: "/onboarding", label: "Onboarding", needs: "checklists.view", icon: ListChecks },
      { to: "/assets", label: "Equipment", needs: "assets.view", icon: Laptop },
      { to: "/roster", label: "Roster", needs: "roster.view", icon: Network },
    ],
  },
  {
    label: "Talent",
    items: [
      { to: "/hiring", label: "Hiring", needs: "hiring.view", icon: UserPlus },
      { to: "/training", label: "Training", needs: "training.view", icon: GraduationCap },
      { to: "/my-appraisal", label: "My appraisal", needs: "self", icon: Star },
      { to: "/appraisal", label: "Appraisal", needs: "appraisal.view", icon: Star },
      { to: "/helpdesk", label: "Helpdesk", needs: "helpdesk.view", icon: LifeBuoy },
      { to: "/document-requests", label: "Document requests", needs: "helpdesk.view", icon: FileText },
      { to: "/my-documents", label: "Documents", needs: "self", icon: FileText },
      { to: "/help", label: "Help", needs: "self", icon: LifeBuoy },
      { to: "/announcements", label: "Announcements", needs: "announcements.manage", icon: Megaphone },
      { to: "/announcements", label: "Notices", needs: "self", icon: Megaphone },
      { to: "/letters", label: "Letters", needs: "letters.view", icon: FileText },
      { to: "/posh", label: "POSH", needs: "posh.manage", icon: ShieldAlert },
    ],
  },
  {
    label: "Time",
    items: [
      { to: "/updates", label: "My updates", needs: "self", icon: Bell },
      { to: "/my-leave", label: "My leave", needs: "self", icon: CalendarOff },
      { to: "/leave", label: "Leave", needs: "leave.view", icon: CalendarOff },
      { to: "/holidays", label: "Holidays", needs: "leave.view", icon: PartyPopper },
      { to: "/attendance", label: "Attendance", needs: "attendance.view", icon: Clock },
      { to: "/attendance/overtime", label: "Overtime", needs: "attendance.view", icon: Timer },
    ],
  },
  {
    label: "Pay",
    items: [
      { to: "/my-payslips", label: "My payslips", needs: "self", icon: FileText },
      { to: "/my-tax", label: "Tax declaration", needs: "self", icon: FileText },
      { to: "/payroll", label: "Payroll", needs: "payroll.view", icon: Banknote },
      { to: "/expenses", label: "Expenses", needs: "expenses.view", icon: Receipt },
      { to: "/payroll/reports", label: "Payroll reports", needs: "payroll.view", icon: PieChart },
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
  analytics: { group: "Overview", label: "Analytics" },
  hiring: { group: "Talent", label: "Hiring" },
  training: { group: "Talent", label: "Training" },
  appraisal: { group: "Talent", label: "Appraisal" },
  letters: { group: "Talent", label: "Letters" },
  posh: { group: "Talent", label: "POSH" },
  approvals: { group: "Overview", label: "Approvals" },
  expenses: { group: "Pay", label: "Expenses" },
  assets: { group: "People", label: "Equipment" },
  onboarding: { group: "People", label: "Onboarding" },
  "org-chart": { group: "People", label: "Org chart" },
  resignation: { group: "People", label: "Resign" },
  resignations: { group: "People", label: "Resignations" },
  dashboard: { group: "Overview", label: "Dashboard" },
  employees: { group: "People", label: "People" },
  roster: { group: "People", label: "Roster" },
  leave: { group: "Time", label: "Leave" },
  "my-leave": { group: "Time", label: "My leave" },
  "my-appraisal": { group: "People", label: "My appraisal" },
  "my-payslips": { group: "Pay", label: "My payslips" },
  "my-tax": { group: "Pay", label: "Tax declaration" },
  updates: { group: "Time", label: "My updates" },
  help: { group: "Talent", label: "Help" },
  helpdesk: { group: "Talent", label: "Helpdesk" },
  "document-requests": { group: "Talent", label: "Document requests" },
  "my-documents": { group: "Talent", label: "Documents" },
  announcements: { group: "Talent", label: "Announcements" },
  holidays: { group: "Time", label: "Holidays" },
  attendance: { group: "Time", label: "Attendance" },
  payroll: { group: "Pay", label: "Payroll" },
  settings: { group: "Settings", label: "Settings" },
};
const LEAF: Record<string, string> = {
  new: "Add employee",
  corrections: "Corrections",
  "mark-many": "Mark many",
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
