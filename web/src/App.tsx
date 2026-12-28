import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { useMe } from "./api/hooks";
import { Shell } from "./components/Shell";
import { CompOffPage } from "./pages/CompOff";
import { Compliance, Muster } from "./pages/Compliance";
import { Attendance } from "./pages/Attendance";
import { AttendanceCalendar } from "./pages/AttendanceCalendar";
import { AttendanceReport } from "./pages/AttendanceReport";
import { Enrolment } from "./pages/Enrolment";
import { AttendanceSettings } from "./pages/AttendanceSettings";
import { Dashboard } from "./pages/Dashboard";
import { Corrections } from "./pages/Corrections";
import { NewEmployee } from "./pages/NewEmployee";
import { EmployeeDetail } from "./pages/EmployeeDetail";
import { Employees } from "./pages/Employees";
import { Payroll } from "./pages/Payroll";
import { Analytics, Appraisal, Hiring, Letters, Posh, Training } from "./pages/Records";
import { Approvals } from "./pages/Approvals";
import { Assets } from "./pages/Assets";
import { MyPayslips } from "./pages/MyPayslips";
import { MyTax } from "./pages/MyTax";
import { MyResignation, Resignations } from "./pages/Resignation";
import { MyLeave } from "./pages/MyLeave";
import { MyAppraisal } from "./pages/MyAppraisal";
import { DocumentQueue, MyDocuments } from "./pages/DocumentRequests";
import { Help } from "./pages/Help";
import { MarkMany } from "./pages/MarkMany";
import { Updates } from "./pages/Updates";
import { Helpdesk } from "./pages/Helpdesk";
import { Announcements } from "./pages/Announcements";
import { Onboarding } from "./pages/Onboarding";
import { Expenses } from "./pages/Expenses";
import { Account } from "./pages/Account";
import { OrgChartPage } from "./pages/OrgChartPage";
import { PayrollReports } from "./pages/PayrollReports";
import { PayrollRunPage } from "./pages/PayrollRun";
import { AccessSettings } from "./pages/AccessSettings";
import { PayrollSettings } from "./pages/PayrollSettings";
import { PayslipPage } from "./pages/Payslip";
import { Holidays } from "./pages/Holidays";
import { Leave } from "./pages/Leave";
import { LeaveSettings } from "./pages/LeaveSettings";
import { Login } from "./pages/Login";
import { Overtime } from "./pages/Overtime";
import { Roster } from "./pages/Roster";
import { Shifts } from "./pages/Shifts";

function RequireLogin() {
  const { data: me, isPending } = useMe();
  if (isPending) return <p className="p-6 text-sm text-ink-soft">Loading</p>;
  return me ? <Outlet /> : <Navigate to="/login" replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireLogin />}>
        <Route element={<Shell />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/holidays" element={<Holidays />} />
          <Route path="/employees" element={<Employees />} />
          <Route path="/employees/new" element={<NewEmployee />} />
          <Route path="/employees/:id" element={<EmployeeDetail />} />
          <Route path="/roster" element={<Roster />} />
          <Route path="/attendance" element={<Attendance />} />
          <Route path="/attendance/calendar" element={<AttendanceCalendar />} />
          <Route path="/attendance/report" element={<AttendanceReport />} />
          <Route path="/attendance/enrolment" element={<Enrolment />} />
          <Route path="/attendance/mark-many" element={<MarkMany />} />
          <Route path="/attendance/corrections" element={<Corrections />} />
          <Route path="/attendance/compliance" element={<Compliance />} />
          <Route path="/attendance/comp-off" element={<CompOffPage />} />
          <Route path="/attendance/muster" element={<Muster />} />
          <Route path="/attendance/overtime" element={<Overtime />} />
          <Route path="/settings/attendance" element={<AttendanceSettings />} />
          <Route path="/my-payslips" element={<MyPayslips />} />
          <Route path="/my-tax" element={<MyTax />} />
          <Route path="/resignation" element={<MyResignation />} />
          <Route path="/resignations" element={<Resignations />} />
          <Route path="/my-leave" element={<MyLeave />} />
          <Route path="/my-appraisal" element={<MyAppraisal />} />
          <Route path="/help" element={<Help />} />
          <Route path="/updates" element={<Updates />} />
          <Route path="/helpdesk" element={<Helpdesk />} />
          <Route path="/document-requests" element={<DocumentQueue />} />
          <Route path="/my-documents" element={<MyDocuments />} />
          <Route path="/announcements" element={<Announcements />} />
          <Route path="/leave" element={<Leave />} />
          <Route path="/settings/leave" element={<LeaveSettings />} />
          <Route path="/payroll" element={<Payroll />} />
          <Route path="/payroll/payslips/:id" element={<PayslipPage />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/hiring" element={<Hiring />} />
          <Route path="/training" element={<Training />} />
          <Route path="/appraisal" element={<Appraisal />} />
          <Route path="/letters" element={<Letters />} />
          <Route path="/posh" element={<Posh />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/expenses" element={<Expenses />} />
          <Route path="/assets" element={<Assets />} />
          <Route path="/onboarding" element={<Onboarding />} />
          <Route path="/account" element={<Account />} />
          <Route path="/org-chart" element={<OrgChartPage />} />
          <Route path="/payroll/reports" element={<PayrollReports />} />
          <Route path="/payroll/:id" element={<PayrollRunPage />} />
          <Route path="/settings/payroll" element={<PayrollSettings />} />
          <Route path="/settings/access" element={<AccessSettings />} />
          <Route path="/settings/shifts" element={<Shifts />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
