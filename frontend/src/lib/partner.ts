export type ContactBrief = {
  id: number;
  full_name: string;
  role: string;
  email: string | null;
  email_status: string;
  linkedin_url: string | null;
};

export type AgencyListItem = {
  id: number;
  name: string;
  website: string;
  country: string | null;
  city: string | null;
  platforms: string[];
  stage: string;
  priority: string | null;
  email_outreach_allowed: boolean;
  last_contacted_at: string | null;
  next_action_at: string | null;
  tags: string[];
  partnership_interest: string[];
  primary_contact: ContactBrief | null;
  contacts_count: number;
  drafts_count: number;
  sent_count: number;
};

export type AgencyPage = { items: AgencyListItem[]; total: number; page: number; page_size: number };

export type Contact = ContactBrief & {
  agency_id: number;
  is_primary: boolean;
  do_not_contact: boolean;
  notes: string | null;
};

export type OutreachMessage = {
  id: number;
  agency_id: number;
  contact_id: number | null;
  contact_name: string | null;
  channel: string;
  sequence_step: string;
  variant_no: number;
  subject: string | null;
  body: string;
  status: string;
  low_personalization: boolean;
  personalization_note: string | null;
  warnings: string[];
  agent_provider: string | null;
  agent_model: string | null;
  offer_emphasis: string | null;
  generation_cost_usd: number | null;
  /** The draft before the Humanize pass; null when the pass did not run. */
  original_subject?: string | null;
  original_body?: string | null;
  humanize_model?: string | null;
  sender_mailbox: string | null;
  recipient_email?: string | null;
  recipient_is_general?: boolean;
  scheduled_at: string | null;
  sent_at: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
};

export type Activity = {
  id: number;
  agency_id: number;
  contact_id: number | null;
  contact_name: string | null;
  type: string;
  text: string | null;
  payload: Record<string, unknown>;
  seen_at: string | null;
  created_at: string;
};

export type AgencyDetail = {
  id: number;
  name: string;
  website: string;
  country: string | null;
  city: string | null;
  timezone: string | null;
  size_range: string | null;
  platforms: string[];
  services: string | null;
  source: string | null;
  clutch_url: string | null;
  linkedin_company_url: string | null;
  general_email: string | null;
  description: string | null;
  fit_notes: string | null;
  priority: string | null;
  stage: string;
  email_outreach_allowed: boolean;
  email_restricted_country: boolean;
  last_contacted_at: string | null;
  next_action_at: string | null;
  tags: string[];
  partnership_interest: string[];
  partnership_notes: string | null;
  created_at: string;
  updated_at: string;
  contacts: Contact[];
  messages: OutreachMessage[];
  activities: Activity[];
};

export type PartnerMeta = {
  country_timezones: Record<string, string>;
  restricted_email_countries: string[];
  partnership_models: { key: string; name: string; enabled: boolean }[];
};

export type PartnershipModel = {
  key: string;
  name: string;
  description: string;
  terms: string;
  params: Record<string, number>;
  enabled: boolean;
  order: number;
};

export const PARTNER_API = "/api/v1/partner-agencies";

export type JobItem = {
  agency_id: number;
  name: string;
  status: "pending" | "running" | "done" | "partial" | "failed" | "skipped";
  reason?: string | null;
  errors: string[];
  notes?: string[];
  created: number;
};

export type GenerationJob = {
  id: number;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  provider: string;
  params: Record<string, unknown>;
  items: JobItem[];
  total: number;
  done: number;
  failed: number;
  skipped: number;
  messages_created: number;
  cost_usd: number | null;
  error: string | null;
  created_at: string | null;
  finished_at: string | null;
};

export type Draft = OutreachMessage & {
  agency_name: string;
  agency_stage: string;
  email_outreach_allowed: boolean;
  blocking: boolean;
};

export type DraftPage = { items: Draft[]; total: number; page: number; page_size: number };

export type PartnerSettings = {
  restricted_email_countries: string[];
  default_provider: string;
  generation_concurrency: number;
  offer: Record<string, string>;
  prompt_template: string;
  general_rules: string;
  channel_rules: Record<string, string>;
  opt_out_line: string;
  /** provider -> channel+step slot -> model */
  default_models: Record<string, Record<string, string>>;
  partnership_models: PartnershipModel[];
  humanize_enabled: boolean;
  /** provider -> model of the Humanize pass; empty Cursor value = the generation model. */
  humanize_models: Record<string, string>;
  /** Empty = the sender name. */
  signature: string;
  banned_phrases: string[];
  /** Days after an email until the next follow-up. */
  follow_up_intervals: Record<string, number>;
  defaults: {
    follow_up_intervals: Record<string, number>;
    humanize_models: Record<string, string>;
    banned_phrases: string[];
    partnership_models: PartnershipModel[];
    offer: Record<string, string>;
    prompt_template: string;
    general_rules: string;
    channel_rules: Record<string, string>;
    opt_out_line: string;
    warning_labels: Record<string, string>;
  };
};

export type ProviderModels = {
  provider: string;
  configured: boolean;
  configuration_name: string | null;
  configuration_model: string | null;
  models: { id: string; name: string }[];
  error: string | null;
};

export function jobFinished(job: GenerationJob | null): boolean {
  return Boolean(job && ["completed", "failed", "cancelled"].includes(job.status));
}
