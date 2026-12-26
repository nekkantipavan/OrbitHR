import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { useMe } from "./api/hooks";
import { Shell } from "./components/Shell";
import { EmployeeDetail } from "./pages/EmployeeDetail";
import { Employees } from "./pages/Employees";
import { Login } from "./pages/Login";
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
          <Route path="/employees" element={<Employees />} />
          <Route path="/employees/:id" element={<EmployeeDetail />} />
          <Route path="/roster" element={<Roster />} />
          <Route path="/settings/shifts" element={<Shifts />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/employees" replace />} />
    </Routes>
  );
}
