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
  workforce_type: string;
  status: "active" | "notice" | "exited";
  joined_on: string | null;
  current_job: CurrentJob | null;
}

export interface Page<T> { count: number; next: string | null; previous: string | null; results: T[] }
export interface Plant { id: string; code: string; name: string; state: string }
