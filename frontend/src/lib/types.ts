export type Ref = { id: string; name: string } | null;
export type Role = "owner" | "branch_manager" | "department_head" | "employee" | "receptionist";

export interface Profile {
  id: string;
  full_name: string;
  email: string;
  role: Role;
  job_title: string | null;
  phone: string | null;
  is_active: boolean;
  primary_branch_id: string | null;
  department_id: string | null;
  whatsapp_opt_in: boolean;
  skills: string[];
  last_login_at: string | null;
  branch_name?: string | null;
  department_name?: string | null;
  branch_roles?: { branch_id: string; role: Role; department_id: string | null }[];
}

export interface Me {
  user: Profile;
  role: Role;
  organization: { id: string; name: string; timezone: string; is_demo: boolean };
  branches: { id: string; name: string; code: string }[];
  departments: { id: string; name: string }[];
  app_env: string;
  integrations: { whatsapp: string; ai: string; storage: string; auth: string; workers: string };
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Task {
  id: string;
  title: string;
  description: string | null;
  status: string;
  priority: string;
  project: { id: string; title: string } | null;
  branch: Ref;
  department: Ref;
  assignee: Ref;
  manager: Ref;
  start_date: string | null;
  deadline: string | null;
  completion_pct: number;
  approved_pct: number;
  weight: number;
  created_at: string;
  updated_at: string;
}

export interface Media {
  id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  kind: string;
  status: string;
  uploaded_at: string | null;
  uploaded_by: string | null;
  url?: string | null;
}

export interface Submission {
  id: string;
  task: { id: string; title: string; approved_pct: number } | null;
  project_id: string | null;
  submitted_by: Ref;
  work_date: string;
  work_done: string;
  completion_pct: number;
  pending_activities: string | null;
  blockers: string | null;
  status: string;
  reviewer: Ref;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string;
  media: Media[];
  can_review?: boolean;
}

export interface Project {
  id: string;
  title: string;
  category: string;
  description: string | null;
  status: string;
  progress: number;
  branch: Ref;
  department: Ref;
  client: Ref;
  manager: Ref;
  start_date: string | null;
  end_date: string | null;
  deadline: string | null;
  budget: number | null;
  delayed: boolean;
  members: number | { id: string; name: string; role: string; job_title: string | null }[];
}

export interface EventItem {
  id: string;
  code: string;
  title: string;
  category: string;
  client_name: string | null;
  branch: Ref;
  department: Ref;
  studio: Ref;
  project_id: string | null;
  description: string | null;
  venue: string | null;
  start_at: string;
  end_at: string;
  deadline: string | null;
  priority: string;
  budget: number | null;
  status: string;
  recurrence: unknown;
  parent_event_id: string | null;
  assignees: { id: string; name: string; role: string }[];
  milestones: { id: string; title: string; due_at: string | null; status: string }[];
}

export interface Lookups {
  branches: { id: string; name: string }[];
  departments: { id: string; name: string; branch_id: string; category: string }[];
  studios: { id: string; name: string; branch_id: string }[];
  people: { id: string; name: string; role: Role; job_title: string | null; branch_id: string | null; department_id: string | null }[];
  projects: { id: string; title: string; branch_id: string; department_id: string | null }[];
  clients: { id: string; name: string }[];
}

export interface Batch {
  id: string;
  branch: Ref;
  name: string;
  dance_style: string | null;
  level: string | null;
  instructor: Ref;
  studio: Ref;
  class_days: number[];
  start_time: string;
  end_time: string;
  capacity: number;
  grace_minutes: number | null;
  is_active: boolean;
  enrolled: number | null;
}

export interface Student {
  id: string;
  full_name: string;
  phone: string | null;
  email: string | null;
  date_of_birth: string | null;
  parent_name: string | null;
  parent_phone: string | null;
  branch: Ref;
  status: string;
  joined_on: string | null;
  notes: string | null;
  batches: { id: string; name: string; status: string }[];
  membership?: { id: string; plan_name: string; end_date: string; status: string; days_left: number; fee_amount: number } | null;
  fee_due?: number;
  qr_token?: string;
}

export interface BranchPerf {
  branch_id: string;
  branch: string;
  code: string;
  city: string | null;
  manager: string | null;
  employees: number;
  active_students: number;
  active_projects: number;
  pending_tasks: number;
  completed_tasks: number;
  overdue_tasks: number;
  completion_rate: number;
  attendance_pct: number;
  status: string;
}

export interface Insight {
  severity: string;
  title: string;
  detail: string;
  link: string | null;
}
