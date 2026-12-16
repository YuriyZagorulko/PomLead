export const PRIMARY_NAV = [
  { href: "/", label: "Dashboard", exact: true },
  { href: "/companies", label: "Companies" },
  { href: "/projects", label: "Projects" },
  { href: "/people", label: "People" },
  { href: "/enrichment", label: "Enrichment" },
  { href: "/tags", label: "Tags" },
  { href: "/outreach", label: "LinkedIn Outreach" },
  { href: "/partner-agencies", label: "Partner Agencies" },
] as const;

export const OUTREACH_STATUSES = [
  ["not_contacted", "Not Contacted"],
  ["connection_requested", "Connection Requested"],
  ["connected", "Connected"],
  ["first_message_sent", "First Message Sent"],
  ["followup_1_sent", "Follow-up 1 Sent"],
  ["followup_2_sent", "Follow-up 2 Sent"],
  ["replied", "Replied"],
  ["interested", "Interested"],
  ["not_interested", "Not Interested"],
  ["do_not_contact", "Do Not Contact"],
] as const;

export function outreachGenerateLabel(count: number) {
  return `Generate Outreach for Selected (${count})`;
}

export function tagListQuery(ids: string[], match: "any" | "all") {
  const query = new URLSearchParams();
  if (ids.length) query.set("tags", ids.join(","));
  if (match === "all") query.set("tag_match", "all");
  return query.toString();
}

export function parseTagQuery(search: string) {
  const query = new URLSearchParams(search);
  return {
    ids: (query.get("tags") || "").split(",").map((item) => item.trim()).filter(Boolean),
    match: query.get("tag_match") === "all" ? "all" : "any",
  } as const;
}

export function enrichmentRunBody(input: {
  companyIds?: number[];
  personIds?: number[];
  allowPaid?: boolean;
  confirmPaid?: boolean;
}) {
  const confirmPaid = Boolean(input.confirmPaid);
  return {
    name: "Enrichment",
    company_ids: input.companyIds ?? [],
    person_ids: input.personIds ?? [],
    tools: ["public_website", "syntax", "mx", "ai_planner"],
    allow_paid: Boolean(input.allowPaid) && confirmPaid,
    confirm_paid: confirmPaid,
    domain_search: false,
    verify_provider: false,
    people_providers: [],
    credit_budget: "34",
  };
}

export const SETTINGS_NAV = [
  { href: "/settings", label: "Overview", exact: true },
  { href: "/settings/directories", label: "Directories" },
  { href: "/settings/integrations", label: "Integrations" },
  { href: "/settings/ai-agents", label: "AI Agents" },
  { href: "/settings/partner-outreach", label: "Partner Outreach" },
] as const;

export const REMOVED_ROUTES = [
  "/lead-finder",
  "/discovery-jobs",
  "/contacts",
  "/email-discovery",
  "/people-search",
  "/sequences",
  "/campaigns",
];

export function removedNavHits(hrefs: string[]): string[] {
  return hrefs.filter((href) => REMOVED_ROUTES.some((route) => href === route || href.startsWith(`${route}/`)));
}

export function blankToNull(value: string): string | null {
  const text = value.trim();
  return text ? text : null;
}

export function splitList(value: string): string[] {
  return value
    .split(/\n|;/)
    .map((part) => part.trim())
    .filter(Boolean);
}

export const IDENTIFICATION_OPTIONS = [
  { value: "anonymous", label: "Anonymous" },
  { value: "probable", label: "Probable" },
  { value: "confirmed", label: "Identified" },
  { value: "not_a_client", label: "Not a client" },
] as const;

export const EMAIL_STATUS_OPTIONS = [
  { value: "not_found", label: "Not found" },
  { value: "unknown", label: "Unknown" },
  { value: "valid", label: "Valid" },
  { value: "invalid", label: "Invalid" },
  { value: "catch_all", label: "Catch-all" },
] as const;

const EMAIL_STATUS_VALUES = new Set<string>(EMAIL_STATUS_OPTIONS.map((item) => item.value));

export function emailStatusForAddress(address: string, current: string): string {
  return address.trim() ? (current === "not_found" ? "unknown" : current) : "not_found";
}

export function isEmailFormat(value: string): boolean {
  const text = value.trim();
  if (!text) return true;
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(text);
}

export function isHttpUrl(value: string): boolean {
  const text = value.trim();
  if (!text) return true;
  try {
    const url = new URL(text);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function toQuery(params: Record<string, string | number | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    query.set(key, String(value));
  }
  return query.toString();
}

export type SourceDraft = { label: string; url: string };

export type CompanyFormState = {
  name: string;
  website: string;
  description: string;
  business_activity: string;
  company_type_id: string;
  industry_id: string;
  country: string;
  city: string;
  founded_year: string;
  employee_count: string;
  employee_range: string;
  linkedin_url: string;
  general_email: string;
  general_email_status: string;
  additional_emails: string;
  phone: string;
  notes: string;
  source: string;
  data_status: string;
  identification_status: string;
  sources: SourceDraft[];
};

export type ProjectFormState = {
  name: string;
  description: string;
  project_type_id: string;
  website: string;
  industry_id: string;
  technologies: string;
  status_id: string;
  launch_date: string;
  linkedin_url: string;
  notes: string;
  source: string;
  data_status: string;
  identification_status: string;
  sources: SourceDraft[];
};

export type PersonFormState = {
  first_name: string;
  last_name: string;
  full_name: string;
  description: string;
  job_title: string;
  responsibilities: string;
  linkedin_url: string;
  primary_email: string;
  primary_email_status: string;
  additional_emails: string;
  phone: string;
  country: string;
  city: string;
  notes: string;
  source: string;
  data_status: string;
  sources: SourceDraft[];
};

export type PayloadResult = { ok: true; body: Record<string, unknown> } | { ok: false; error: string };

function idOrNull(value: string): number | null {
  return value ? Number(value) : null;
}

function sourcePayload(
  sources: SourceDraft[],
): { ok: false; error: string } | { ok: true; sources: { label: string; url: string | null }[] } {
  const cleaned = [];
  for (const source of sources) {
    const label = source.label.trim();
    const url = source.url.trim();
    if (!label && !url) continue;
    if (!label) return { ok: false, error: "Each source needs a label" };
    if (url && !isHttpUrl(url)) return { ok: false, error: "Source URL must start with http:// or https://" };
    cleaned.push({ label, url: url || null });
  }
  return { ok: true, sources: cleaned };
}

function emailEntries(value: string): { ok: false; error: string } | { ok: true; emails: { email: string; status: string }[] } {
  const emails = [];
  for (const line of value.split(/\n|;/)) {
    const text = line.trim();
    if (!text) continue;
    const [rawEmail, rawStatus] = text.split("|").map((part) => part.trim());
    if (!rawEmail || !isEmailFormat(rawEmail)) return { ok: false, error: `Invalid email format: ${rawEmail || text}` };
    const status = (rawStatus || "unknown").toLowerCase().replace("-", "_");
    if (!EMAIL_STATUS_VALUES.has(status) || status === "not_found") {
      return { ok: false, error: `Email status for ${rawEmail} must be valid, invalid, catch_all, or unknown` };
    }
    emails.push({ email: rawEmail, status });
  }
  return { ok: true, emails };
}

export function formatStoredEmails(entries: { email: string; status: string }[]): string {
  return entries
    .map((item) => (item.status && item.status !== "unknown" ? `${item.email} | ${item.status}` : item.email))
    .join("\n");
}

export function emptyCompanyForm(): CompanyFormState {
  return {
    name: "",
    website: "",
    description: "",
    business_activity: "",
    company_type_id: "",
    industry_id: "",
    country: "",
    city: "",
    founded_year: "",
    employee_count: "",
    employee_range: "",
    linkedin_url: "",
    general_email: "",
    general_email_status: "not_found",
    additional_emails: "",
    phone: "",
    notes: "",
    source: "",
    data_status: "unconfirmed",
    identification_status: "anonymous",
    sources: [],
  };
}

export function companyPayload(form: CompanyFormState): PayloadResult {
  if (!form.name.trim()) return { ok: false, error: "Company name is required" };
  if (!isHttpUrl(form.website)) return { ok: false, error: "Website must start with http:// or https://" };
  if (!isHttpUrl(form.linkedin_url)) return { ok: false, error: "LinkedIn URL must start with http:// or https://" };
  if (!isEmailFormat(form.general_email)) return { ok: false, error: "General email format is invalid" };
  const extra = emailEntries(form.additional_emails);
  if (!extra.ok) return extra;
  if (form.founded_year.trim() && !/^\d{4}$/.test(form.founded_year.trim())) {
    return { ok: false, error: "Founded year must be a four-digit year" };
  }
  if (form.employee_count.trim() && !/^\d+$/.test(form.employee_count.trim())) {
    return { ok: false, error: "Employee count must be a whole number" };
  }
  const sources = sourcePayload(form.sources);
  if (!sources.ok) return sources;
  return {
    ok: true,
    body: {
      name: form.name.trim(),
      website: blankToNull(form.website),
      description: blankToNull(form.description),
      business_activity: blankToNull(form.business_activity),
      company_type_id: idOrNull(form.company_type_id),
      industry_id: idOrNull(form.industry_id),
      country: blankToNull(form.country),
      city: blankToNull(form.city),
      founded_year: form.founded_year.trim() ? Number(form.founded_year) : null,
      employee_count: form.employee_count.trim() ? Number(form.employee_count) : null,
      employee_range: blankToNull(form.employee_range),
      linkedin_url: blankToNull(form.linkedin_url),
      general_email: blankToNull(form.general_email),
      general_email_status: emailStatusForAddress(form.general_email, form.general_email_status),
      additional_emails: extra.emails,
      phone: blankToNull(form.phone),
      notes: blankToNull(form.notes),
      source: blankToNull(form.source),
      data_status: form.data_status || "unconfirmed",
      identification_status: form.identification_status || "anonymous",
      sources: sources.sources,
    },
  };
}

export function emptyProjectForm(): ProjectFormState {
  return {
    name: "",
    description: "",
    project_type_id: "",
    website: "",
    industry_id: "",
    technologies: "",
    status_id: "",
    launch_date: "",
    linkedin_url: "",
    notes: "",
    source: "",
    data_status: "unconfirmed",
    identification_status: "anonymous",
    sources: [],
  };
}

export function projectPayload(form: ProjectFormState): PayloadResult {
  if (!form.name.trim()) return { ok: false, error: "Project name is required" };
  if (!isHttpUrl(form.website)) return { ok: false, error: "Website must start with http:// or https://" };
  if (!isHttpUrl(form.linkedin_url)) return { ok: false, error: "LinkedIn URL must start with http:// or https://" };
  if (form.launch_date && !/^\d{4}-\d{2}-\d{2}$/.test(form.launch_date)) {
    return { ok: false, error: "Launch date must use YYYY-MM-DD" };
  }
  const sources = sourcePayload(form.sources);
  if (!sources.ok) return sources;
  return {
    ok: true,
    body: {
      name: form.name.trim(),
      description: blankToNull(form.description),
      project_type_id: idOrNull(form.project_type_id),
      website: blankToNull(form.website),
      industry_id: idOrNull(form.industry_id),
      technologies: splitList(form.technologies),
      status_id: idOrNull(form.status_id),
      launch_date: form.launch_date || null,
      linkedin_url: blankToNull(form.linkedin_url),
      notes: blankToNull(form.notes),
      source: blankToNull(form.source),
      data_status: form.data_status || "unconfirmed",
      identification_status: form.identification_status || "anonymous",
      sources: sources.sources,
    },
  };
}

export function emptyPersonForm(): PersonFormState {
  return {
    first_name: "",
    last_name: "",
    full_name: "",
    description: "",
    job_title: "",
    responsibilities: "",
    linkedin_url: "",
    primary_email: "",
    primary_email_status: "not_found",
    additional_emails: "",
    phone: "",
    country: "",
    city: "",
    notes: "",
    source: "",
    data_status: "unconfirmed",
    sources: [],
  };
}

export function personPayload(form: PersonFormState): PayloadResult {
  if (!form.full_name.trim() && !form.first_name.trim() && !form.last_name.trim()) {
    return { ok: false, error: "A name is required" };
  }
  if (!isHttpUrl(form.linkedin_url)) return { ok: false, error: "LinkedIn URL must start with http:// or https://" };
  if (!isEmailFormat(form.primary_email)) return { ok: false, error: "Primary email format is invalid" };
  const extra = emailEntries(form.additional_emails);
  if (!extra.ok) return extra;
  const sources = sourcePayload(form.sources);
  if (!sources.ok) return sources;
  return {
    ok: true,
    body: {
      first_name: blankToNull(form.first_name),
      last_name: blankToNull(form.last_name),
      full_name: blankToNull(form.full_name),
      description: blankToNull(form.description),
      job_title: blankToNull(form.job_title),
      responsibilities: blankToNull(form.responsibilities),
      linkedin_url: blankToNull(form.linkedin_url),
      primary_email: blankToNull(form.primary_email),
      primary_email_status: emailStatusForAddress(form.primary_email, form.primary_email_status),
      additional_emails: extra.emails,
      phone: blankToNull(form.phone),
      country: blankToNull(form.country),
      city: blankToNull(form.city),
      notes: blankToNull(form.notes),
      source: blankToNull(form.source),
      data_status: form.data_status || "unconfirmed",
      sources: sources.sources,
    },
  };
}

export function companyToForm(company: {
  name: string;
  website: string | null;
  description: string | null;
  business_activity: string | null;
  company_type: { id: number } | null;
  industry: { id: number } | null;
  country: string | null;
  city: string | null;
  founded_year: number | null;
  employee_count: number | null;
  employee_range: string | null;
  linkedin_url: string | null;
  general_email: string | null;
  general_email_status: string;
  additional_emails: { email: string; status: string }[];
  phone: string | null;
  notes: string | null;
  source: string | null;
  data_status: string;
  identification_status: string;
  sources: { label: string; url: string | null }[];
}): CompanyFormState {
  return {
    name: company.name,
    website: company.website || "",
    description: company.description || "",
    business_activity: company.business_activity || "",
    company_type_id: company.company_type ? String(company.company_type.id) : "",
    industry_id: company.industry ? String(company.industry.id) : "",
    country: company.country || "",
    city: company.city || "",
    founded_year: company.founded_year ? String(company.founded_year) : "",
    employee_count: company.employee_count != null ? String(company.employee_count) : "",
    employee_range: company.employee_range || "",
    linkedin_url: company.linkedin_url || "",
    general_email: company.general_email || "",
    general_email_status: company.general_email_status || (company.general_email ? "unknown" : "not_found"),
    additional_emails: formatStoredEmails(company.additional_emails),
    phone: company.phone || "",
    notes: company.notes || "",
    source: company.source || "",
    data_status: company.data_status,
    identification_status: company.identification_status || "anonymous",
    sources: company.sources.map((source) => ({ label: source.label, url: source.url || "" })),
  };
}

export function projectToForm(project: {
  name: string;
  description: string | null;
  project_type: { id: number } | null;
  website: string | null;
  industry: { id: number } | null;
  technologies: string[];
  status: { id: number } | null;
  launch_date: string | null;
  linkedin_url: string | null;
  notes: string | null;
  source: string | null;
  data_status: string;
  identification_status: string;
  sources: { label: string; url: string | null }[];
}): ProjectFormState {
  return {
    name: project.name,
    description: project.description || "",
    project_type_id: project.project_type ? String(project.project_type.id) : "",
    website: project.website || "",
    industry_id: project.industry ? String(project.industry.id) : "",
    technologies: project.technologies.join("\n"),
    status_id: project.status ? String(project.status.id) : "",
    launch_date: project.launch_date || "",
    linkedin_url: project.linkedin_url || "",
    notes: project.notes || "",
    source: project.source || "",
    data_status: project.data_status,
    identification_status: project.identification_status || "anonymous",
    sources: project.sources.map((source) => ({ label: source.label, url: source.url || "" })),
  };
}

export function personToForm(person: {
  first_name: string | null;
  last_name: string | null;
  full_name: string;
  description: string | null;
  job_title: string | null;
  responsibilities: string | null;
  linkedin_url: string | null;
  primary_email: string | null;
  primary_email_status: string;
  additional_emails: { email: string; status: string }[];
  phone: string | null;
  country: string | null;
  city: string | null;
  notes: string | null;
  source: string | null;
  data_status: string;
  sources: { label: string; url: string | null }[];
}): PersonFormState {
  return {
    first_name: person.first_name || "",
    last_name: person.last_name || "",
    full_name: person.full_name || "",
    description: person.description || "",
    job_title: person.job_title || "",
    responsibilities: person.responsibilities || "",
    linkedin_url: person.linkedin_url || "",
    primary_email: person.primary_email || "",
    primary_email_status: person.primary_email_status || (person.primary_email ? "unknown" : "not_found"),
    additional_emails: formatStoredEmails(person.additional_emails),
    phone: person.phone || "",
    country: person.country || "",
    city: person.city || "",
    notes: person.notes || "",
    source: person.source || "",
    data_status: person.data_status,
    sources: person.sources.map((source) => ({ label: source.label, url: source.url || "" })),
  };
}
