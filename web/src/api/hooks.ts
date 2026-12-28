import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./client";
import type {
  TaxDeclaration,
  AccessRole,
  AccessUser,
  PermissionInfo,
  AttendancePolicy,
  Badge,
  BankAccount,
  Contact,
  Correction,
  DailyAttendance,
  Designation,
  Device,
  Holiday,
  LeaveBalance,
  LeaveRequestRow,
  LeaveType,
  AttendanceReport,
  Me,
  OrgUnit,
  OvertimeReport,
  Page,
  PayComponent,
  PayrollRun,
  PayrollRunDetail,
  PayslipDetail,
  Person,
  PersonAttendance,
  PersonDocument,
  Plant,
  Roster,
  RotationPattern,
  SalaryRow,
  Shift,
  Statutory,
  StatutoryRuleRow,
  UnmatchedPunch,
} from "./types";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    retry: false,
    staleTime: 60_000,
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (error) {
        // Not signed in is an answer, not a failure.
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return null;
        throw error;
      }
    },
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { tenant: string; username: string; password: string; code?: string }) =>
      api<Me>("/auth/login", { method: "POST", body }),
    onSuccess: (me) => client.setQueryData(["me"], me),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      client.clear();
      client.setQueryData(["me"], null);
    },
  });
}

export function usePeople(search: string, page: number, filters: Record<string, string> = {}) {
  return useQuery({
    queryKey: ["people", search, page, filters],
    placeholderData: keepPreviousData,
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page) });
      if (search) params.set("search", search);
      for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
      return api<Page<Person>>(`/people?${params}`);
    },
  });
}

export function usePlants() {
  return useQuery({ queryKey: ["plants"], staleTime: 5 * 60_000, queryFn: () => api<Plant[]>("/plants") });
}

export function usePerson(id: string) {
  return useQuery({ queryKey: ["person", id], queryFn: () => api<Person>(`/people/${id}`) });
}

export function useContacts(id: string) {
  return useQuery({ queryKey: ["contacts", id], queryFn: () => api<Contact[]>(`/people/${id}/contacts`) });
}
export function useAddContact(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Contact>) => api<Contact>(`/people/${id}/contacts`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["contacts", id] }),
  });
}
export function useRemoveContact(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (contactId: string) => api<void>(`/people/${id}/contacts/${contactId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["contacts", id] }),
  });
}

export function useStatutory(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["statutory", id], enabled, queryFn: () => api<Statutory>(`/people/${id}/statutory`) });
}
export function useSaveStatutory(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Statutory>) => api<Statutory>(`/people/${id}/statutory`, { method: "PUT", body }),
    onSuccess: (data) => client.setQueryData(["statutory", id], data),
  });
}

export function useBankAccounts(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["bank", id], enabled, queryFn: () => api<BankAccount[]>(`/people/${id}/bank-accounts`) });
}
export function useAddBankAccount(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<BankAccount>(`/people/${id}/bank-accounts`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["bank", id] }),
  });
}

export function useDocuments(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["documents", id], enabled, queryFn: () => api<PersonDocument[]>(`/people/${id}/documents`) });
}
export function useSetPhoto(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File | null) => {
      if (file === null) return api<void>(`/people/${id}/photo`, { method: "DELETE" });
      const body = new FormData();
      body.append("file", file);
      return api<unknown>(`/people/${id}/photo`, { method: "PUT", body });
    },
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["person", id] });
      client.invalidateQueries({ queryKey: ["people"] });
    },
  });
}
export function useUploadDocument(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: FormData) => api<PersonDocument>(`/people/${id}/documents`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents", id] }),
  });
}
export function useReviewDocument(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { documentId: string; decision: "verified" | "rejected"; note?: string }) =>
      api<PersonDocument>(`/people/${id}/documents/${v.documentId}/review`, { method: "POST", body: { decision: v.decision, note: v.note } }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["documents", id] });
      client.invalidateQueries({ queryKey: ["approvals"] });
    },
  });
}
export function useRemoveDocument(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => api<void>(`/people/${id}/documents/${documentId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents", id] }),
  });
}

export function useOrgLists(enabled: boolean) {
  const units = useQuery({ queryKey: ["org-units"], enabled, staleTime: 5 * 60_000, queryFn: () => api<OrgUnit[]>("/org-units") });
  const designations = useQuery({ queryKey: ["designations"], enabled, staleTime: 5 * 60_000, queryFn: () => api<Designation[]>("/designations") });
  const plants = useQuery({ queryKey: ["plants"], enabled, staleTime: 5 * 60_000, queryFn: () => api<Plant[]>("/plants") });
  return { units: units.data ?? [], designations: designations.data ?? [], plants: plants.data ?? [] };
}

export function useCreatePerson() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Person>("/people", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["people"] }),
  });
}

export function useUpdatePerson(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Person>(`/people/${id}`, { method: "PATCH", body }),
    onSuccess: (data) => {
      client.setQueryData(["person", id], data);
      client.invalidateQueries({ queryKey: ["people"] });
    },
  });
}

export function useChangeJob(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Person>(`/people/${id}/employment`, { method: "POST", body }),
    onSuccess: (data) => {
      client.setQueryData(["person", id], data);
      client.invalidateQueries({ queryKey: ["people"] });
    },
  });
}

export function useShifts(enabled = true) {
  return useQuery({ queryKey: ["shifts"], enabled, queryFn: () => api<Shift[]>("/shifts") });
}
export function useSaveShift(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id ? api<Shift>(`/shifts/${id}`, { method: "PATCH", body }) : api<Shift>("/shifts", { method: "POST", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["shifts"] });
      client.invalidateQueries({ queryKey: ["patterns"] });
      client.invalidateQueries({ queryKey: ["roster"] });
    },
  });
}
export function usePatterns(enabled = true) {
  return useQuery({ queryKey: ["patterns"], enabled, queryFn: () => api<RotationPattern[]>("/rotation-patterns") });
}
export function useSavePattern(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id
        ? api<RotationPattern>(`/rotation-patterns/${id}`, { method: "PATCH", body })
        : api<RotationPattern>("/rotation-patterns", { method: "POST", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["patterns"] });
      client.invalidateQueries({ queryKey: ["roster"] });
    },
  });
}

export function useRoster(plant: string, week: string) {
  return useQuery({
    queryKey: ["roster", plant, week],
    enabled: Boolean(plant),
    queryFn: () => api<Roster>(`/roster?plant=${plant}&week=${week}`),
  });
}
export type RosterRest = {
  required: number;
  warnings: { person: { id: string; employee_code: string; name: string }; date: string; rest_hours: number; required: number }[];
};
export function useRosterRest(plant: string, week: string, enabled: boolean) {
  return useQuery({
    queryKey: ["roster", "rest", plant, week],
    enabled: enabled && Boolean(plant),
    queryFn: () => api<RosterRest>(`/attendance/roster-rest?plant=${plant}&week=${week}`),
  });
}
export function useSetOverride() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { person: string; date: string; shift: string | null; clear?: boolean }) =>
      v.clear
        ? api<void>(`/roster/overrides?person=${v.person}&date=${v.date}`, { method: "DELETE" })
        : api<unknown>("/roster/overrides", { method: "PUT", body: { person: v.person, date: v.date, shift: v.shift } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["roster"] }),
  });
}

export function useDaily(plant: string, date: string) {
  return useQuery({
    queryKey: ["attendance", plant, date],
    enabled: Boolean(plant && date),
    queryFn: () => api<DailyAttendance>(`/attendance?plant=${plant}&date=${date}`),
  });
}
export function useProcessDay() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { plant: string; date: string }) =>
      api<{ date: string; people: number }>("/attendance/process", { method: "POST", body: v }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["attendance"] }),
  });
}
export function useCorrections(status: string) {
  return useQuery({
    queryKey: ["corrections", status],
    queryFn: () => api<Correction[]>(`/regularisations${status ? `?status=${status}` : ""}`),
  });
}
export function useRequestCorrection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Correction>("/regularisations", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["corrections"] }),
  });
}
export function useDecideCorrection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; decision: "approve" | "reject"; note: string }) =>
      api<Correction>(`/regularisations/${v.id}/decide`, { method: "POST", body: { decision: v.decision, note: v.note } }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["corrections"] });
      client.invalidateQueries({ queryKey: ["attendance"] });
    },
  });
}
export function useOvertime(plant: string, from: string, to: string) {
  return useQuery({
    queryKey: ["overtime", plant, from, to],
    enabled: Boolean(plant && from && to),
    queryFn: () => api<OvertimeReport>(`/attendance/overtime?plant=${plant}&from=${from}&to=${to}`),
  });
}
export function useDevices(enabled = true) {
  return useQuery({ queryKey: ["devices"], enabled, queryFn: () => api<Device[]>("/devices") });
}
export function useSaveDevice(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id ? api<Device>(`/devices/${id}`, { method: "PATCH", body }) : api<Device>("/devices", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["devices"] }),
  });
}
export function usePolicy(enabled = true) {
  return useQuery({ queryKey: ["attendance-policy"], enabled, queryFn: () => api<AttendancePolicy>("/attendance/policy") });
}
export function useSavePolicy() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: AttendancePolicy) => api<AttendancePolicy>("/attendance/policy", { method: "PATCH", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["attendance-policy"] });
    },
  });
}
export function useUnmatched(enabled = true) {
  return useQuery({
    queryKey: ["unmatched"],
    enabled,
    queryFn: () => api<UnmatchedPunch[]>("/attendance/unmatched-punches"),
  });
}
export function useBadges(personId: string, enabled: boolean) {
  return useQuery({ queryKey: ["badges", personId], enabled, queryFn: () => api<Badge[]>(`/people/${personId}/badges`) });
}
export function useAddBadge(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (badge_id: string) => api<Badge>(`/people/${personId}/badges`, { method: "POST", body: { badge_id } }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["badges", personId] });
      client.invalidateQueries({ queryKey: ["unmatched"] });
      client.invalidateQueries({ queryKey: ["attendance"] });
    },
  });
}
export function useStopBadge(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<Badge>(`/badges/${id}/deactivate`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["badges", personId] }),
  });
}

export function useLeaveTypes(enabled = true) {
  return useQuery({ queryKey: ["leave-types"], enabled, queryFn: () => api<LeaveType[]>("/leave-types") });
}
export function useSaveLeaveType(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id
        ? api<LeaveType>(`/leave-types/${id}`, { method: "PATCH", body })
        : api<LeaveType>("/leave-types", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["leave-types"] }),
  });
}
export function useHolidays(year: number) {
  return useQuery({ queryKey: ["holidays", year], queryFn: () => api<Holiday[]>(`/holidays?year=${year}`) });
}
export function useAddHoliday() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { date: string; name: string; plant: string | null }) =>
      api<Holiday>("/holidays", { method: "POST", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["holidays"] });
      client.invalidateQueries({ queryKey: ["attendance"] });
    },
  });
}
export function useRemoveHoliday() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/holidays/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["holidays"] });
      client.invalidateQueries({ queryKey: ["attendance"] });
    },
  });
}
export function useLeaveRequests(status: string) {
  return useQuery({
    queryKey: ["leave-requests", status],
    queryFn: () => api<LeaveRequestRow[]>(`/leave-requests${status ? `?status=${status}` : ""}`),
  });
}
function refreshLeave(client: ReturnType<typeof useQueryClient>) {
  client.invalidateQueries({ queryKey: ["leave-requests"] });
  client.invalidateQueries({ queryKey: ["leave-balances"] });
  client.invalidateQueries({ queryKey: ["attendance"] });
}
export function useRequestLeave() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<LeaveRequestRow>("/leave-requests", { method: "POST", body }),
    onSuccess: () => refreshLeave(client),
  });
}
export function useDecideLeave() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; decision: "approve" | "reject"; note: string }) =>
      api<LeaveRequestRow>(`/leave-requests/${v.id}/decide`, { method: "POST", body: { decision: v.decision, note: v.note } }),
    onSuccess: () => refreshLeave(client),
  });
}
export function useCancelLeave() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<LeaveRequestRow>(`/leave-requests/${id}/cancel`, { method: "POST" }),
    onSuccess: () => refreshLeave(client),
  });
}
export function useLeavePreview(person: string, start: string, end: string, half: boolean) {
  return useQuery({
    queryKey: ["leave-preview", person, start, end, half],
    enabled: Boolean(person && start && end && end >= start),
    retry: false,
    queryFn: () =>
      api<{ days: string; year: number }>(
        `/leave-requests/preview?person=${person}&start=${start}&end=${end}${half ? "&half_day=1" : ""}`,
      ),
  });
}
export function useLeaveBalances(personId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["leave-balances", personId],
    enabled,
    queryFn: () => api<LeaveBalance[]>(`/people/${personId}/leave-balances`),
  });
}

export function usePayComponents(enabled = true) {
  return useQuery({ queryKey: ["pay-components"], enabled, queryFn: () => api<PayComponent[]>("/pay-components") });
}
export function useSavePayComponent(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id
        ? api<PayComponent>(`/pay-components/${id}`, { method: "PATCH", body })
        : api<PayComponent>("/pay-components", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["pay-components"] }),
  });
}
export function useStatutoryRules() {
  return useQuery({ queryKey: ["statutory-rules"], queryFn: () => api<StatutoryRuleRow[]>("/statutory-rules") });
}
export function useAddRule() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<StatutoryRuleRow>("/statutory-rules", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["statutory-rules"] }),
  });
}
export function useSalary(personId: string, enabled = true) {
  return useQuery({
    queryKey: ["salary", personId],
    enabled,
    queryFn: () => api<SalaryRow[]>(`/people/${personId}/salary`),
  });
}
export function useAssignSalary(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<SalaryRow>(`/people/${personId}/salary`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["salary", personId] }),
  });
}
export type Loan = {
  id: string; amount: string; instalment: string; starts_on: string; note: string;
  recovered: string; outstanding: string; status: "active" | "repaid" | "cancelled";
};
export function useLoans(personId: string) {
  return useQuery({ queryKey: ["loans", personId], queryFn: () => api<Loan[]>(`/people/${personId}/loans`) });
}
export function useGiveLoan(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { amount: string; instalment: string; starts_on: string; note: string }) =>
      api<Loan>(`/people/${personId}/loans`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["loans", personId] }),
  });
}
export function useCancelLoan(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<Loan>(`/loans/${id}/cancel`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["loans", personId] }),
  });
}
export type Who = { employee_code: string; name: string };
export type Variance = { previous: { year: number; month: number } | null; rows: (Who & { before: string; now: string; change: string })[] };
export type BonusReport = { total: string; rows: (Who & { days: string; wage: string; bonus: string })[] };
export type GratuityReport = { total: string; rows: (Who & { joined: string; years: number; eligible: boolean; wage: string; amount: string })[] };
export type RunCheck = {
  ready: boolean;
  employees: number;
  issues: { code: string; level: "stop" | "warn"; text: string; people: string[] }[];
};
export function useRunCheck(runId: string, enabled: boolean) {
  return useQuery({ queryKey: ["run-check", runId], enabled, queryFn: () => api<RunCheck>(`/payroll-runs/${runId}/check`) });
}
export function useVariance(runId: string, enabled: boolean) {
  return useQuery({ queryKey: ["variance", runId], enabled, queryFn: () => api<Variance>(`/payroll-runs/${runId}/variance`) });
}
export function usePayrollReport<T>(path: string, enabled: boolean) {
  return useQuery({ queryKey: ["payroll-report", path], enabled, retry: false, queryFn: () => api<T>(`/payroll-reports/${path}`) });
}
export type ChartPerson = { id: string; employee_code: string; name: string; designation: string };
export type OrgChart = {
  total: number;
  units: { id: string; name: string; kind: string; parent: string | null; people: ChartPerson[] }[];
  unassigned: ChartPerson[];
};
export function useOrgChart(plant: string) {
  return useQuery({ queryKey: ["org-chart", plant], enabled: Boolean(plant), queryFn: () => api<OrgChart>(`/org-chart?plant=${plant}`) });
}
export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api<void>("/auth/password", { method: "POST", body }),
  });
}
export type Settlement = {
  on: string;
  gratuity: { years: number; eligible: boolean; amount: string } | null;
  loans_outstanding: string;
  leave_left: { code: string; name: string; days: string }[];
  assets_not_returned?: { tag: string; kind: string; make_model: string }[];
};
export function useExitPerson(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { last_working_day: string }) => api<unknown>(`/people/${personId}/exit`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries(),
  });
}
export function useSettlement(personId: string, enabled: boolean) {
  return useQuery({ queryKey: ["settlement", personId], enabled, queryFn: () => api<Settlement>(`/people/${personId}/settlement`) });
}
export type Claim = {
  id: string; person: { id: string; employee_code: string; name: string }; spent_on: string; category: string;
  amount: string; description: string; status: "pending" | "approved" | "rejected" | "paid"; requested_by_id: string;
  has_receipt?: boolean; receipt_name?: string;
};
export function useClaims(enabled: boolean) {
  return useQuery({ queryKey: ["claims"], enabled, queryFn: () => api<Claim[]>("/expense-claims") });
}
export function useAddClaim() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { person: string; spent_on: string; category: string; amount: string; description: string }) =>
      api<Claim>("/expense-claims", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["claims"] }),
  });
}
export function useAttachReceipt() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) => {
      const body = new FormData();
      body.append("file", file);
      return api<Claim>(`/expense-claims/${id}/receipt`, { method: "POST", body });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["claims"] }),
  });
}
export function useClaimAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: "approve" | "reject" | "paid" }) =>
      action === "paid"
        ? api<Claim>(`/expense-claims/${id}/paid`, { method: "POST" })
        : api<Claim>(`/expense-claims/${id}/decide`, { method: "POST", body: { decision: action } }),
    onSuccess: () => client.invalidateQueries(),
  });
}
export type Approval = { kind: string; id: string; who: string; summary: string; link: string; waiting_days: number; overdue: boolean };
export function useApprovals() {
  return useQuery({ queryKey: ["approvals"], queryFn: () => api<{ count: number; items: Approval[] }>("/approvals") });
}
export function usePayrollRuns() {
  return useQuery({ queryKey: ["payroll-runs"], queryFn: () => api<PayrollRun[]>("/payroll-runs") });
}
export function useCreateRun() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { year: number; month: number; plant: string }) =>
      api<PayrollRun>("/payroll-runs", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["payroll-runs"] }),
  });
}
export function usePayrollRun(id: string) {
  return useQuery({ queryKey: ["payroll-run", id], queryFn: () => api<PayrollRunDetail>(`/payroll-runs/${id}`) });
}
function refreshRun(client: ReturnType<typeof useQueryClient>, id: string) {
  client.invalidateQueries({ queryKey: ["payroll-run", id] });
  client.invalidateQueries({ queryKey: ["payroll-runs"] });
  client.invalidateQueries({ queryKey: ["payslip"] });
}
export function useBuildRun(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (allow_unresolved: boolean) =>
      api<PayrollRun>(`/payroll-runs/${id}/generate`, { method: "POST", body: { allow_unresolved } }),
    onSuccess: () => refreshRun(client, id),
  });
}
export function useApproveRun(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<PayrollRun>(`/payroll-runs/${id}/approve`, { method: "POST", body: {} }),
    onSuccess: () => refreshRun(client, id),
  });
}
export type BankAdvice = { count: number; total: string; skipped: { employee_code: string; reason: string }[] };
export function useBankAdvice(runId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["bank-advice", runId],
    enabled,
    queryFn: () => api<BankAdvice>(`/payroll-runs/${runId}/bank-advice`),
  });
}

export type ReturnFiles = {
  pf: { count: number; skipped: { employee_code: string; reason: string }[] };
  esi: { count: number; skipped: { employee_code: string; reason: string }[] };
};
export function useReturnFiles(runId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["return-files", runId],
    enabled,
    queryFn: () => api<ReturnFiles>(`/payroll-runs/${runId}/return-files`),
  });
}

export function usePayslip(id: string) {
  return useQuery({ queryKey: ["payslip", id], queryFn: () => api<PayslipDetail>(`/payslips/${id}`) });
}

export function usePersonAttendance(person: string, from: string, to: string) {
  return useQuery({
    queryKey: ["attendance", "person", person, from, to],
    enabled: Boolean(person),
    queryFn: () => api<PersonAttendance>(`/people/${person}/attendance?from=${from}&to=${to}`),
  });
}

export function useAttendanceReport(plant: string, from: string, to: string) {
  return useQuery({
    queryKey: ["attendance", "report", plant, from, to],
    enabled: Boolean(plant && from && to),
    queryFn: () => api<AttendanceReport>(`/attendance/report?plant=${plant}&from=${from}&to=${to}`),
  });
}

export type Enrolment = {
  plant: { id: string; name: string };
  rows: { person: { id: string; employee_code: string; name: string }; badge_ids: string[] }[];
  totals: { staff: number; enrolled: number; not_enrolled: number };
};
export function useEnrolment(plant: string) {
  return useQuery({
    queryKey: ["attendance", "enrolment", plant],
    enabled: Boolean(plant),
    queryFn: () => api<Enrolment>(`/attendance/enrolment?plant=${plant}`),
  });
}

export function useUsers(enabled = true) {
  return useQuery({ queryKey: ["users"], enabled, queryFn: () => api<AccessUser[]>("/users") });
}
export function useAccessRoles(enabled = true) {
  return useQuery({ queryKey: ["access-roles"], enabled, queryFn: () => api<AccessRole[]>("/roles") });
}
export function usePermissionCatalogue(enabled = true) {
  return useQuery({ queryKey: ["permission-catalogue"], enabled, queryFn: () => api<PermissionInfo[]>("/permissions") });
}
export function useCreateUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; email: string; password: string; roles: string[] }) =>
      api<AccessUser>("/users", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}
export function useUpdateUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; roles?: string[]; is_active?: boolean; email?: string }) =>
      api<AccessUser>(`/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}
export function useSetUserPlants() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, plants }: { id: string; plants: string[] }) =>
      api<{ plants: string[] }>(`/users/${id}/plants`, { method: "PUT", body: { plants } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}
export function useSetUserDepartments() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, departments }: { id: string; departments: string[] }) =>
      api<{ departments: string[] }>(`/users/${id}/departments`, { method: "PUT", body: { departments } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}
export function useResetPassword() {
  return useMutation({
    mutationFn: ({ id, password }: { id: string; password: string }) =>
      api<void>(`/users/${id}/password`, { method: "POST", body: { password } }),
  });
}
export function useResetMfa() {
  return useMutation({ mutationFn: (id: string) => api<void>(`/users/${id}/mfa-reset`, { method: "POST" }) });
}
export function useSaveAccessRole() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id?: string; name?: string; permissions: string[] }) =>
      id ? api<AccessRole>(`/roles/${id}`, { method: "PATCH", body }) : api<AccessRole>("/roles", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["access-roles"] }),
  });
}
export function useDeleteAccessRole() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/roles/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["access-roles"] }),
  });
}

export type Asset = {
  id: string; tag: string; kind: string; make_model: string; serial_no: string; notes: string;
  status: "in_stock" | "issued" | "retired"; holder: { id: string; employee_code: string; name: string } | null;
  issue_id: string | null;
};
export type AssetIssue = {
  id: string; asset: { id: string; tag: string; kind: string; make_model: string };
  issued_on: string; returned_on: string | null; note: string; condition_back: string;
};
function refreshAssets(client: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    client.invalidateQueries({ queryKey: ["assets"] }),
    client.invalidateQueries({ queryKey: ["person-assets"] }),
    client.invalidateQueries({ queryKey: ["settlement"] }),
  ]);
}
export function useAssets(enabled: boolean) {
  return useQuery({ queryKey: ["assets"], enabled, queryFn: () => api<Asset[]>("/assets") });
}
export function useAddAsset() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Asset>) => api<Asset>("/assets", { method: "POST", body }),
    onSuccess: () => refreshAssets(client),
  });
}
export function useRetireAsset() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<Asset>(`/assets/${id}`, { method: "PATCH", body: { is_retired: true } }),
    onSuccess: () => refreshAssets(client),
  });
}
export function usePersonAssets(personId: string, enabled = true) {
  return useQuery({ queryKey: ["person-assets", personId], enabled, queryFn: () => api<AssetIssue[]>(`/people/${personId}/assets`) });
}
export function useIssueAsset(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { asset: string; issued_on?: string; note?: string }) =>
      api<AssetIssue>(`/people/${personId}/assets`, { method: "POST", body }),
    onSuccess: () => refreshAssets(client),
  });
}
export function useReturnAsset() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ issue, ...body }: { issue: string; returned_on?: string; condition?: string }) =>
      api<AssetIssue>(`/asset-issues/${issue}/return`, { method: "POST", body }),
    onSuccess: () => refreshAssets(client),
  });
}

export function usePersonLogin(personId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["person-login", personId],
    enabled,
    queryFn: () => api<{ user: string | null; username: string | null }>(`/people/${personId}/login`),
  });
}
export function useLinkLogin(personId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (user: string | null) => api(`/people/${personId}/login`, { method: "PUT", body: { user } }),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["person-login", personId] }),
        client.invalidateQueries({ queryKey: ["users"] }),
      ]),
  });
}

export type MyLeaveData = {
  balances: { leave_type: { id: string; code: string; name: string }; quota: string | null; used: string; pending: string; remaining: string | null }[];
  requests: { id: string; leave_type: { code: string; name: string }; start_date: string; end_date: string; half_day: boolean; days: string; reason: string; status: string }[];
  types: { id: string; code: string; name: string }[];
};
export function useMyLeave(enabled: boolean) {
  return useQuery({ queryKey: ["my-leave"], enabled, queryFn: () => api<MyLeaveData>("/me/leave") });
}
export function useAskLeave() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api("/me/leave", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-leave"] }),
  });
}

export type ChecklistKind = "onboarding" | "offboarding";
export type ChecklistTask = { id: string; title: string; done_on: string | null };
export function useChecklist(personId: string, kind: ChecklistKind, enabled = true) {
  return useQuery({
    queryKey: ["checklist", personId, kind],
    enabled,
    queryFn: () => api<{ kind: string; tasks: ChecklistTask[] }>(`/people/${personId}/checklist?kind=${kind}`),
  });
}
export function useStartChecklist(personId: string, kind: ChecklistKind) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/people/${personId}/checklist`, { method: "POST", body: { kind } }),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: ["checklist"] }), client.invalidateQueries({ queryKey: ["checklist-desk"] })]),
  });
}
export function useToggleTask() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<ChecklistTask>(`/checklist-tasks/${id}/toggle`, { method: "POST", body: {} }),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: ["checklist"] }), client.invalidateQueries({ queryKey: ["checklist-desk"] })]),
  });
}
export function useChecklistDesk(kind: ChecklistKind, enabled = true) {
  return useQuery({
    queryKey: ["checklist-desk", kind],
    enabled,
    queryFn: () => api<{ person: { id: string; employee_code: string; name: string }; done: number; total: number }[]>(`/checklists?kind=${kind}`),
  });
}
export function useTemplates(kind: ChecklistKind, enabled = true) {
  return useQuery({
    queryKey: ["checklist-templates", kind],
    enabled,
    queryFn: () => api<{ id: string; kind: string; title: string }[]>(`/checklist-templates?kind=${kind}`),
  });
}
export function useAddTemplate() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: ChecklistKind; title: string }) => api("/checklist-templates", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["checklist-templates"] }),
  });
}
export function useRemoveTemplate() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/checklist-templates/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["checklist-templates"] }),
  });
}

export type TicketNote = { id: string; author: string; body: string; internal: boolean; created_at: string };
export type Ticket = {
  id: string;
  person: { id: string; employee_code: string; name: string };
  category: string;
  subject: string;
  body: string;
  status: "open" | "in_progress" | "resolved" | "closed";
  priority: "low" | "normal" | "high";
  created_at: string;
  resolved_at: string | null;
  notes?: TicketNote[];
};
export function useMyTickets(enabled: boolean) {
  return useQuery({ queryKey: ["my-tickets"], enabled, queryFn: () => api<Ticket[]>("/me/tickets") });
}
export function useMyTicket(id: string | null) {
  return useQuery({ queryKey: ["my-ticket", id], enabled: !!id, queryFn: () => api<Ticket>(`/me/tickets/${id}`) });
}
export function useRaiseTicket() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api("/me/tickets", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-tickets"] }),
  });
}
export function useReplyMine(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: string) => api(`/me/tickets/${id}/notes`, { method: "POST", body: { body } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-ticket", id] }),
  });
}
export function useTicketDesk(status: string) {
  return useQuery({ queryKey: ["tickets", status], queryFn: () => api<Ticket[]>(`/tickets${status ? `?status=${status}` : ""}`) });
}
export function useTicket(id: string | null) {
  return useQuery({ queryKey: ["ticket", id], enabled: !!id, queryFn: () => api<Ticket>(`/tickets/${id}`) });
}
export function useUpdateTicket(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api(`/tickets/${id}`, { method: "PATCH", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["tickets"] });
      client.invalidateQueries({ queryKey: ["ticket", id] });
    },
  });
}
export function useAnswerTicket(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { body: string; internal: boolean }) => api(`/tickets/${id}/notes`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["ticket", id] }),
  });
}

export type Announcement = { id: string; title: string; body: string; starts_on: string | null; ends_on: string | null; plant: string | null; created_at: string };
export function useAnnouncements(all = false) {
  return useQuery({ queryKey: ["announcements", all], queryFn: () => api<Announcement[]>(`/announcements${all ? "?all=1" : ""}`) });
}
export function usePostAnnouncement() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api("/announcements", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["announcements"] }),
  });
}
export function useRemoveAnnouncement() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`/announcements/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["announcements"] }),
  });
}

export type UpdateItem = { kind: "leave" | "expense" | "ticket" | "payslip" | "notice"; at: string; text: string; link: string };
export function useMyUpdates(enabled: boolean) {
  return useQuery({
    queryKey: ["my-updates"],
    enabled,
    refetchInterval: 60_000,
    queryFn: () => api<{ unread: number; items: UpdateItem[] }>("/me/updates"),
  });
}
export function useMarkUpdatesSeen() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api("/me/updates/seen", { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-updates"] }),
  });
}

export type SalaryStructure = {
  id: string;
  name: string;
  pf_applicable: boolean;
  esi_applicable: boolean;
  pt_applicable: boolean;
  lines: { component: { id: string; code: string; name: string }; amount: string; percent?: string | null; percent_of?: string | null }[];
};
export function useSalaryStructures(enabled: boolean) {
  return useQuery({ queryKey: ["salary-structures"], enabled, queryFn: () => api<SalaryStructure[]>("/salary-structures") });
}
export function useSaveStructure() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api("/salary-structures", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["salary-structures"] }),
  });
}
export function useUpdateStructure(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api(`/salary-structures/${id}`, { method: "PUT", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["salary-structures"] }),
  });
}
export function useDeleteStructure() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`/salary-structures/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["salary-structures"] }),
  });
}

export type ApprovalPolicy = { kind: string; sla_days: number | null };
export function useApprovalPolicies(enabled: boolean) {
  return useQuery({ queryKey: ["approval-policies"], queryFn: () => api<ApprovalPolicy[]>("/approval-policies"), enabled });
}
export function useSetApprovalPolicy() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: ApprovalPolicy) => api(`/approval-policies/${v.kind}`, { method: "PUT", body: { sla_days: v.sla_days } }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["approval-policies"] });
      client.invalidateQueries({ queryKey: ["approvals"] });
    },
  });
}

export function useSaveGeofence(plantId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { enabled: boolean; latitude?: string; longitude?: string; geofence_m?: number }) =>
      api(`/plants/${plantId}/geofence`, { method: "PUT", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["plants"] }),
  });
}
export function useCheckInEnabled(enabled: boolean) {
  return useQuery({ queryKey: ["check-in-enabled"], enabled, queryFn: () => api<{ enabled: boolean }>("/me/check-in") });
}
export function useCheckIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { latitude: string; longitude: string }) => api<{ punched_at: string }>("/me/check-in", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["attendance"] }),
  });
}

export type MyAppraisalRow = {
  cycle: string;
  name: string;
  starts_on: string;
  ends_on: string;
  open: boolean;
  self_rating: number | null;
  self_comments: string;
  final_rating: number | null;
  final_comments: string;
};
export function useMyAppraisals() {
  return useQuery({ queryKey: ["my-appraisals"], queryFn: () => api<MyAppraisalRow[]>("/me/appraisals") });
}
export function useSaveSelfReview(cycle: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { rating: number; comments: string }) => api(`/me/appraisals/${cycle}`, { method: "PUT", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-appraisals"] }),
  });
}

export type DocumentRequestRow = {
  id: string;
  person: { id: string; employee_code: string; name: string };
  kind: string;
  kind_label: string;
  note: string;
  status: "requested" | "ready" | "declined";
  response: string;
  created_at: string;
  handled_at: string | null;
};
export function useMyDocumentRequests() {
  return useQuery({ queryKey: ["my-document-requests"], queryFn: () => api<DocumentRequestRow[]>("/me/document-requests") });
}
export function useAskDocument() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: string; note: string }) => api("/me/document-requests", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-document-requests"] }),
  });
}
export function useDocumentRequests(enabled: boolean) {
  return useQuery({ queryKey: ["document-requests"], enabled, queryFn: () => api<DocumentRequestRow[]>("/document-requests") });
}
export function useHandleDocumentRequest() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; status: "ready" | "declined"; response: string }) =>
      api(`/document-requests/${v.id}`, { method: "PATCH", body: { status: v.status, response: v.response } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["document-requests"] }),
  });
}

export function useMyTaxDeclaration(year: number) {
  return useQuery({
    queryKey: ["my-tax-declaration", year],
    queryFn: () => api<TaxDeclaration>(`/me/tax-declaration?year=${year}`),
  });
}

export function useSaveMyTaxDeclaration(year: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { regime: "new" | "old"; deductions: Record<string, string> }) =>
      api<TaxDeclaration>(`/me/tax-declaration?year=${year}`, { method: "PUT", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-tax-declaration", year] }),
  });
}
