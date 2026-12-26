import { TabLinks } from "./ui";

const TABS = [
  { to: "/attendance", label: "Today", end: true },
  { to: "/attendance/calendar", label: "Calendar" },
  { to: "/attendance/report", label: "Reports" },
  { to: "/attendance/corrections", label: "Corrections" },
  { to: "/attendance/overtime", label: "Overtime" },
];

export function AttendanceTabs() {
  return <TabLinks tabs={TABS} />;
}
