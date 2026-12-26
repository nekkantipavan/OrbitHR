export interface Tenant { id: string; code: string; name: string }
export interface Me { id: string; username: string; tenant: Tenant; permissions: string[] }

export interface CurrentJob {
  designation: string;
  plant: string;
  department: string | null;
  default_shift: string;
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
  current_job: CurrentJob | null;
}

export interface Page<T> { count: number; next: string | null; previous: string | null; results: T[] }
export interface Plant { id: string; code: string; name: string; state: string }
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
export interface Statutory { pan: string; uan: string; pf_number: string; esi_number: string }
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
  created_at: string;
}
