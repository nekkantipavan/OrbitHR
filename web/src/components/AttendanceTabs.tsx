import { TabLinks } from "./ui";

const TABS = [
  { to: "/attendance", label: "Today", end: true },
  { to: "/attendance/calendar", label: "Calendar" },
  { to: "/attendance/report", label: "Reports" },
  { to: "/attendance/enrolment", label: "Enrolment" },
  { to: "/attendance/mark-many", label: "Mark many" },
  { to: "/attendance/corrections", label: "Corrections" },
  { to: "/attendance/overtime", label: "Overtime" },
  { to: "/attendance/compliance", label: "Compliance" },
  { to: "/attendance/muster", label: "Muster roll" },
  { to: "/attendance/comp-off", label: "Comp-off" },
];

export function AttendanceTabs() {
  return <TabLinks tabs={TABS} />;
}
