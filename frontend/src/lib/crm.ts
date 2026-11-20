import { apiFetch } from "@/lib/api";
import { toQuery } from "@/lib/crm-logic";

export type Lookup = {
  id: number;
  kind: string;
  name: string;
  slug: string;
  is_active: boolean;
  sort_order: number;
};

export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
};

export type ImportResult = {
  created: number;
  skipped: number;
  errors: { row: number; message: string }[];
};

export type StoredEmail = { email: string; status: string };

export type Tag = {
  id: number;
  name: string;
  color: string | null;
  description: string | null;
  is_system: boolean;
  company_count?: number;
  person_count?: number;
  project_count?: number;
};

export type CompanyListItem = {
  id: number;
  name: string;
  website: string | null;
  country: string | null;
  city: string | null;
  company_type: Lookup | null;
  industry: Lookup | null;
  general_email: string | null;
  general_email_status: string;
  source: string | null;
  data_status: string;
  identification_status: string;
  tags?: Tag[];
  created_at: string;
  updated_at: string;
};

export type PersonBrief = {
  id: number;
  full_name: string;
  job_title: string | null;
  primary_email: string | null;
  linkedin_url: string | null;
};

export type CompanyBrief = { id: number; name: string };
export type ProjectBrief = { id: number; name: string };

export type CompanyPersonLink = {
  id: number;
  job_title: string | null;
  department: string | null;
  relationship_type: string | null;
  is_current: boolean;
  start_date: string | null;
  end_date: string | null;
  notes: string | null;
  company: CompanyBrief;
  person: PersonBrief;
};

export type CompanyProjectLink = {
  id: number;
  relationship_type: string | null;
  notes: string | null;
  company: CompanyBrief;
  project: ProjectBrief;
};

export type ProjectPersonLink = {
  id: number;
  role: string | null;
  notes: string | null;
  project: ProjectBrief;
  person: PersonBrief;
};

export type CompanyDetail = CompanyListItem & {
  description: string | null;
  business_activity: string | null;
  founded_year: number | null;
  employee_count: number | null;
  employee_range: string | null;
  linkedin_url: string | null;
  additional_emails: StoredEmail[];
  phone: string | null;
  notes: string | null;
  sources: { label: string; url: string | null }[];
  people: CompanyPersonLink[];
  projects: CompanyProjectLink[];
};

export type ProjectListItem = {
  id: number;
  name: string;
  website: string | null;
  project_type: Lookup | null;
  industry: Lookup | null;
  status: Lookup | null;
  launch_date: string | null;
  source: string | null;
  data_status: string;
  identification_status: string;
  tags?: Tag[];
  companies: CompanyBrief[];
  created_at: string;
  updated_at: string;
};

export type ProjectDetail = ProjectListItem & {
  description: string | null;
  technologies: string[];
  linkedin_url: string | null;
  notes: string | null;
  sources: { label: string; url: string | null }[];
  company_links: CompanyProjectLink[];
  people: ProjectPersonLink[];
};

export type PersonListItem = {
  id: number;
  full_name: string;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  primary_email: string | null;
  primary_email_status: string;
  linkedin_url: string | null;
  country: string | null;
  city: string | null;
  source: string | null;
  data_status: string;
  tags?: Tag[];
  companies: { link_id: number; id: number; name: string; job_title: string | null }[];
  created_at: string;
  updated_at: string;
};

export type PersonDetail = PersonListItem & {
  description: string | null;
  responsibilities: string | null;
  additional_emails: StoredEmail[];
  phone: string | null;
  notes: string | null;
  sources: { label: string; url: string | null }[];
  company_links: CompanyPersonLink[];
  projects: ProjectPersonLink[];
};

export type DashboardData = {
  companies: number;
  projects: number;
  people: number;
  confirmed: number;
  unconfirmed: number;
  recent_companies: { id: number; name: string; data_status: string; created_at: string }[];
  recent_projects: { id: number; name: string; data_status: string; created_at: string }[];
  recent_people: { id: number; name: string; data_status: string; created_at: string }[];
};

export function crmPath(path: string, params?: Record<string, string | number | null | undefined>): string {
  const query = params ? toQuery(params) : "";
  return query ? `${path}?${query}` : path;
}

export async function importCsv(path: string, file: File): Promise<ImportResult> {
  const body = new FormData();
  body.append("file", file);
  return apiFetch<ImportResult>(path, { method: "POST", body });
}

export async function downloadCsv(path: string, filename: string): Promise<void> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error("Export failed");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
