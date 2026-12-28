import type { ShiftRef } from "../lib/shift";

export interface Tenant { id: string; code: string; name: string }
export interface Me { id: string; username: string; person_id?: string | null; mfa_enabled?: boolean; tenant: Tenant; permissions: string[] }

export interface CurrentJob {
  designation: string;
  plant: string;
  department: string | null;
  shift: ShiftRef | null;
  rotation_pattern: { id: string; name: string } | null;
  rotation_start: string | null;
  valid_from: string;
}

export interface Person {
  id: string;
  employee_code: string;
  first_name: string;
  last_name: string;
  full_name: string;
  date_of_birth?: string | null;
  gender?: string;
  workforce_type: string;
  status: "active" | "notice" | "exited";
  joined_on: string | null;
  probation_ends?: string | null;
  middle_name?: string;
  display_name?: string;
  work_email?: string;
  work_phone?: string;
  marital_status?: string;
  nationality?: string;
  mother_tongue?: string;
  home_state?: string;
  tshirt_size?: string;
  personal_email?: string;
  current_address?: string;
  permanent_address?: string;
  previous_job_title?: string;
  interests?: string;
  professional_summary?: string;
  reports_to?: { id: string; name: string } | null;
  direct_reports?: number;
  has_photo?: boolean;
  current_job: CurrentJob | null;
}

export interface Page<T> { count: number; next: string | null; previous: string | null; results: T[] }
export interface Plant { id: string; code: string; name: string; state: string; latitude?: string | null; longitude?: string | null; geofence_m?: number | null; mobile_checkin?: boolean }
export interface OrgUnit { id: string; code: string; name: string; kind: string; plant: string; parent: string | null }
export interface Designation { id: string; name: string }

export interface Contact {
  id: string;
  kind: "mobile" | "email" | "address_current" | "address_permanent" | "emergency";
  value: string;
  contact_name: string;
  relation: string;
  is_primary: boolean;
}
export interface Statutory { pan: string; uan: string; pf_number: string; esi_number: string; aadhaar_name?: string; aadhaar_dob?: string }
export interface BankAccount {
  id: string;
  holder_name: string;
  bank_name: string;
  account_number_masked: string;
  ifsc: string;
  is_primary: boolean;
}

export interface PersonDocument {
  id: string;
  doc_type: string;
  title: string;
  original_name: string;
  content_type: string;
  size: number;
  expires_on: string | null;
  is_expired: boolean;
  review_status: "pending" | "verified" | "rejected";
  review_note: string;
  created_at: string;
}

export interface Shift extends ShiftRef {
  name: string;
  start_time: string | null;
  end_time: string | null;
  ends_next_day: boolean;
  is_active: boolean;
}
export interface RotationPattern {
  id: string;
  name: string;
  is_active: boolean;
  step_shifts: { id: string; code: string; colour: string }[];
}
export interface RosterCell {
  date: string;
  shift: ShiftRef | null;
  source: "fixed" | "rotation" | "override" | null;
  in_plant: boolean;
}
export interface Roster {
  plant: { id: string; name: string };
  week_start: string;
  days: string[];
  shifts: Shift[];
  rows: { person: { id: string; employee_code: string; name: string }; designation: string; days: RosterCell[] }[];
}

export interface AttendanceRow {
  person: { id: string; employee_code: string; name: string };
  designation: string;
  status: string;
  shift?: ShiftRef | null;
  first_in?: string | null;
  last_out?: string | null;
  punch_count?: number;
  worked_minutes?: number;
  late_minutes?: number;
  early_out_minutes?: number;
  overtime_minutes?: number;
  regularised?: boolean;
}
export interface DailyAttendance {
  plant: { id: string; name: string };
  date: string;
  summary: Record<string, number>;
  rows: AttendanceRow[];
}
export interface Correction {
  id: string;
  person: { id: string; employee_code: string; name: string };
  date: string;
  requested_in: string;
  requested_out: string;
  reason: string;
  status: "pending" | "approved" | "rejected";
  requested_by_id: string;
  decided_by_id: string | null;
  decided_at: string | null;
  decision_note: string;
}
export interface OvertimeReport {
  plant: { id: string; name: string };
  from: string;
  to: string;
  rows: { person: { id: string; employee_code: string; name: string }; overtime_minutes: number; days: number }[];
}
export interface Device {
  id: string;
  code: string;
  name: string;
  plant: string;
  plant_name: string;
  is_active: boolean;
  last_seen_at: string | null;
  kind?: string;
  location?: string;
  notes?: string;
}
export interface AttendancePolicy {
  grace_minutes: number;
  half_day_minutes: number;
  full_day_minutes: number;
  overtime_after_minutes: number;
  weekly_hours: number;
  daily_hours: number;
  days_in_row: number;
  rest_hours: number;
  quarter_overtime_hours: number;
  allow_biometric?: boolean;
  allow_rfid?: boolean;
  allow_qr?: boolean;
}
export interface Badge {
  id: string;
  badge_id: string;
  is_active: boolean;
  created_at: string;
}
export interface UnmatchedPunch {
  id: string;
  badge_id: string;
  device_code: string;
  method: string;
  punched_at: string;
}

export interface LeaveType {
  id: string;
  code: string;
  name: string;
  is_paid: boolean;
  annual_days: string | null;
  is_active: boolean;
  notice_days: number;
  max_days_per_request: string | null;
  reason_required: boolean;
  allowed_in_probation: boolean;
  carry_forward_max: string;
  accrual?: "yearly" | "monthly";
}
export interface Holiday {
  id: string;
  date: string;
  name: string;
  plant: string | null;
  plant_name: string | null;
}
export interface LeaveRequestRow {
  id: string;
  person: { id: string; employee_code: string; name: string };
  leave_type: { id: string; code: string; name: string };
  start_date: string;
  end_date: string;
  half_day: boolean;
  days: string;
  reason: string;
  status: "pending" | "approved" | "rejected" | "cancelled";
  requested_by_id: string;
  decided_by_id: string | null;
  decided_at: string | null;
  decision_note: string;
}
export interface LeaveBalance {
  leave_type: { id: string; code: string; name: string };
  quota: string | null;
  used: string;
  pending: string;
  remaining: string | null;
}

export type PayComponent = {
  id: string;
  code: string;
  name: string;
  kind: "earning" | "deduction";
  pf_wage: boolean;
  esi_wage: boolean;
  prorate: boolean;
  sort_order: number;
  is_active: boolean;
};

export type StatutoryRuleRow = {
  id: string;
  kind: "pf" | "esi" | "pt" | "ot" | "lwf" | "bonus" | "gratuity" | "tds" | "tds_old";
  state: string;
  effective_from: string;
  rules: Record<string, unknown>;
};

export type SalaryRow = {
  id: string;
  valid_from: string;
  valid_to: string | null;
  pf_applicable: boolean;
  esi_applicable: boolean;
  pt_applicable: boolean;
  monthly_gross: string;
  lines: { component: { id: string; code: string; name: string; kind: "earning" | "deduction" }; amount: string }[];
};

export type PayrollRun = {
  id: string;
  year: number;
  month: number;
  plant: { id: string; name: string };
  status: "draft" | "approved";
  created_by_id: string;
  generated_by_id: string | null;
  generated_at: string | null;
  approved_by_id: string | null;
  approved_at: string | null;
  summary: { payslips?: number; no_salary?: string[]; unresolved?: number; gross?: string; net?: string; missing_rules?: string[] };
};

export type PayslipRow = {
  id: string;
  person: { id: string; employee_code: string; name: string };
  paid_days: string;
  lop_days: string;
  gross: string;
  deductions: string;
  net: string;
  employer_cost: string;
  warnings: number;
};

export type PayrollRunDetail = PayrollRun & { payslips: PayslipRow[] };

export type PayslipDetail = PayslipRow & {
  run: PayrollRun;
  days_in_month: number;
  snapshot: { warnings?: string[]; unresolved_days?: string[]; rules?: Record<string, string> };
  lines: { code: string; name: string; kind: "earning" | "deduction" | "employer"; amount: string; basis: string }[];
};

export interface PersonAttendance {
  person: { id: string; employee_code: string; name: string };
  days: (Omit<AttendanceRow, "person" | "designation"> & { date: string })[];
}

export interface AttendanceReportRow {
  person: { id: string; employee_code: string; name: string };
  present: number;
  half_day: number;
  absent: number;
  off: number;
  missing_punch: number;
  leave: number;
  holiday: number;
  marked: number;
  late_days: number;
  late_minutes: number;
}
export interface AttendanceReport {
  plant: { id: string; name: string };
  from: string;
  to: string;
  days: number;
  totals: Record<string, number>;
  rows: AttendanceReportRow[];
}

export interface AccessUser { id: string; username: string; email: string; is_active: boolean; person_id: string | null; roles: string[]; plants?: string[]; departments?: string[] }
export interface AccessRole { id: string; code: string; name: string; is_system: boolean; permissions: string[] }
export interface PermissionInfo { key: string; description: string }

export type TaxDeclaration = {
  year: number;
  financial_year: string;
  regime: "new" | "old";
  deductions: Record<string, string>;
  limits: Record<string, string>;
  old_regime_available: boolean;
  counted: string;
};
