/** Pure helpers for the Partner Agencies section (no React, no fetch) so they can be unit-tested. */

export const STAGES = [
  ["new", "New"],
  ["researched", "Researched"],
  ["contacted", "Contacted"],
  ["follow_up_1_sent", "Follow-up 1 sent"],
  ["follow_up_2_sent", "Follow-up 2 sent"],
  ["no_response", "No response"],
  ["replied", "Replied"],
  ["call_booked", "Call booked"],
  ["call_done", "Call done"],
  ["test_project", "Test project"],
  ["partner", "Partner"],
  ["not_now", "Not now"],
  ["not_interested", "Not interested"],
  ["do_not_contact", "Do not contact"],
] as const;

export type Stage = (typeof STAGES)[number][0];

export const STAGE_LABELS: Record<string, string> = Object.fromEntries(STAGES);

/** Colour family per stage, used by the badge. */
export function stageTone(stage: string): "neutral" | "active" | "warm" | "won" | "paused" | "lost" {
  switch (stage) {
    case "new":
    case "researched":
      return "neutral";
    case "contacted":
    case "follow_up_1_sent":
    case "follow_up_2_sent":
      return "active";
    case "replied":
    case "call_booked":
    case "call_done":
    case "test_project":
      return "warm";
    case "partner":
      return "won";
    case "no_response":
    case "not_now":
      return "paused";
    default:
      return "lost";
  }
}

export const SIZE_RANGES = ["1", "2-9", "10-49", "50+"] as const;
export const PLATFORMS = ["WordPress", "Webflow", "Shopify", "HubSpot", "Custom/React", "Other"] as const;
export const SOURCES = ["Clutch", "LinkedIn", "Google", "Referral", "Other"] as const;
export const PRIORITIES = ["A", "B", "C"] as const;
export const CONTACT_ROLES = ["Founder", "CEO", "Head of Delivery", "Project Manager", "Other"] as const;
export const EMAIL_STATUSES = ["unknown", "verified", "invalid", "bounced"] as const;

export const EMAIL_STATUS_ICONS: Record<string, { icon: string; label: string; tone: string }> = {
  verified: { icon: "✓", label: "Verified", tone: "ok" },
  unknown: { icon: "?", label: "Not verified", tone: "" },
  invalid: { icon: "✕", label: "Invalid", tone: "danger" },
  bounced: { icon: "↩", label: "Bounced", tone: "danger" },
};

export const CHANNEL_LABELS: Record<string, string> = {
  email: "Email",
  linkedin_note: "LinkedIn connection note",
  linkedin_dm: "LinkedIn DM",
};

export const STEP_LABELS: Record<string, string> = {
  initial: "Initial",
  follow_up_1: "Follow-up 1",
  follow_up_2: "Follow-up 2",
  custom: "Custom",
};

export const ACTIVITY_LABELS: Record<string, string> = {
  note: "Note",
  stage_change: "Stage changed",
  email_sent: "Email sent",
  email_reply: "Email reply",
  email_bounce: "Email bounced",
  linkedin_request_sent: "LinkedIn request sent",
  linkedin_message_sent: "LinkedIn message sent",
  call_booked: "Call booked",
  call_done: "Call done",
  partnership_change: "Partnership interest",
};

export const DEFAULT_RESTRICTED_EMAIL_COUNTRIES: string[] = [];

export type EmailRecipient = { address: string | null; general: boolean };

/** Where an email to this contact goes: its own address, else the agency's general address. */
export function emailRecipient(generalEmail: string | null | undefined, contact: { email: string | null } | null): EmailRecipient {
  if (contact?.email) return { address: contact.email, general: false };
  return generalEmail ? { address: generalEmail, general: true } : { address: null, general: false };
}

/** The contact an initial email is written for: the primary usable contact, else the first usable one. */
export function emailContact<T extends { is_primary: boolean; do_not_contact: boolean }>(contacts: T[]): T | null {
  const usable = contacts.filter((contact) => !contact.do_not_contact);
  return usable.find((contact) => contact.is_primary) ?? usable[0] ?? null;
}

export function recipientLabel(recipient: EmailRecipient): string {
  if (!recipient.address) return "no email address";
  return recipient.general ? `${recipient.address} (general address)` : recipient.address;
}

export const DESCRIPTION_HINT =
  "Записывайте не только факты, но и что вам понравилось в их работе — это пойдёт в первую строку письма.";

export function isRestrictedCountry(country: string, restricted: string[]): boolean {
  const code = country.trim().toUpperCase();
  return code.length === 2 && restricted.map((item) => item.toUpperCase()).includes(code);
}

// ------------------------------------------------------------------ form

export type ContactForm = {
  id?: number;
  full_name: string;
  role: string;
  email: string;
  email_status: string;
  linkedin_url: string;
  is_primary: boolean;
  do_not_contact: boolean;
  notes: string;
};

export type AgencyForm = {
  name: string;
  website: string;
  country: string;
  city: string;
  timezone: string;
  size_range: string;
  platforms: string[];
  services: string;
  source: string;
  clutch_url: string;
  linkedin_company_url: string;
  general_email: string;
  description: string;
  fit_notes: string;
  priority: string;
  stage: string;
  email_outreach_allowed: boolean;
  /** True once the user has touched the checkbox; until then it follows the country. */
  email_outreach_touched: boolean;
  next_action_at: string;
  tags: string;
  contacts: ContactForm[];
};

export function emptyContact(isPrimary = false): ContactForm {
  return {
    full_name: "",
    role: "Other",
    email: "",
    email_status: "unknown",
    linkedin_url: "",
    is_primary: isPrimary,
    do_not_contact: false,
    notes: "",
  };
}

export function emptyAgencyForm(): AgencyForm {
  return {
    name: "",
    website: "",
    country: "",
    city: "",
    timezone: "",
    size_range: "",
    platforms: [],
    services: "",
    source: "",
    clutch_url: "",
    linkedin_company_url: "",
    general_email: "",
    description: "",
    fit_notes: "",
    priority: "",
    stage: "new",
    email_outreach_allowed: true,
    email_outreach_touched: false,
    next_action_at: "",
    tags: "",
    contacts: [],
  };
}

/** Apply a country change: default timezone and email permission follow it unless set by hand. */
export function withCountry(
  form: AgencyForm,
  country: string,
  timezones: Record<string, string>,
  restricted: string[],
): AgencyForm {
  const code = country.trim().toUpperCase();
  const previousDefault = timezones[form.country.trim().toUpperCase()] || "";
  const timezoneFollows = !form.timezone || form.timezone === previousDefault;
  return {
    ...form,
    country,
    timezone: timezoneFollows ? timezones[code] || "" : form.timezone,
    email_outreach_allowed: form.email_outreach_touched ? form.email_outreach_allowed : !isRestrictedCountry(code, restricted),
  };
}

/** ISO datetime → value for <input type="datetime-local"> in the browser's timezone. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

type DetailLike = {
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
  next_action_at: string | null;
  tags: string[];
  contacts: {
    id: number;
    full_name: string;
    role: string;
    email: string | null;
    email_status: string;
    linkedin_url: string | null;
    is_primary: boolean;
    do_not_contact: boolean;
    notes: string | null;
  }[];
};

export function formFromDetail(detail: DetailLike): AgencyForm {
  return {
    name: detail.name,
    website: detail.website,
    country: detail.country || "",
    city: detail.city || "",
    timezone: detail.timezone || "",
    size_range: detail.size_range || "",
    platforms: [...detail.platforms],
    services: detail.services || "",
    source: detail.source || "",
    clutch_url: detail.clutch_url || "",
    linkedin_company_url: detail.linkedin_company_url || "",
    general_email: detail.general_email || "",
    description: detail.description || "",
    fit_notes: detail.fit_notes || "",
    priority: detail.priority || "",
    stage: detail.stage,
    email_outreach_allowed: detail.email_outreach_allowed,
    email_outreach_touched: true,
    next_action_at: toLocalInput(detail.next_action_at),
    tags: detail.tags.join(", "),
    contacts: detail.contacts.map((contact) => ({
      id: contact.id,
      full_name: contact.full_name,
      role: contact.role,
      email: contact.email || "",
      email_status: contact.email_status,
      linkedin_url: contact.linkedin_url || "",
      is_primary: contact.is_primary,
      do_not_contact: contact.do_not_contact,
      notes: contact.notes || "",
    })),
  };
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export type PayloadResult = { ok: true; body: Record<string, unknown> } | { ok: false; error: string };

export function agencyPayload(form: AgencyForm): PayloadResult {
  if (!form.name.trim()) return { ok: false, error: "Name is required." };
  if (!form.website.trim()) return { ok: false, error: "Website is required." };
  const country = form.country.trim().toUpperCase();
  if (country && !/^[A-Z]{2}$/.test(country)) return { ok: false, error: "Country must be a two-letter ISO code, e.g. US." };
  if (form.general_email.trim() && !EMAIL_RE.test(form.general_email.trim())) {
    return { ok: false, error: "General email is not a valid address." };
  }
  const contacts = form.contacts.filter((contact) => contact.full_name.trim() || contact.email.trim() || contact.linkedin_url.trim());
  for (const [index, contact] of contacts.entries()) {
    if (!contact.full_name.trim()) return { ok: false, error: `Contact ${index + 1}: name is required.` };
    if (contact.email.trim() && !EMAIL_RE.test(contact.email.trim())) {
      return { ok: false, error: `Contact ${contact.full_name.trim()}: email is not valid.` };
    }
  }
  if (contacts.filter((contact) => contact.is_primary).length > 1) return { ok: false, error: "Only one contact can be primary." };
  const blank = (value: string) => (value.trim() ? value.trim() : null);
  return {
    ok: true,
    body: {
      name: form.name.trim(),
      website: form.website.trim(),
      country: country || null,
      city: blank(form.city),
      timezone: blank(form.timezone),
      size_range: blank(form.size_range),
      platforms: form.platforms,
      services: blank(form.services),
      source: blank(form.source),
      clutch_url: blank(form.clutch_url),
      linkedin_company_url: blank(form.linkedin_company_url),
      general_email: blank(form.general_email),
      description: blank(form.description),
      fit_notes: blank(form.fit_notes),
      priority: blank(form.priority),
      stage: form.stage || "new",
      email_outreach_allowed: form.email_outreach_allowed,
      next_action_at: fromLocalInput(form.next_action_at),
      tags: form.tags.split(",").map((tag) => tag.trim()).filter(Boolean),
      contacts: contacts.map((contact) => ({
        ...(contact.id ? { id: contact.id } : {}),
        full_name: contact.full_name.trim(),
        role: contact.role,
        email: blank(contact.email),
        email_status: contact.email_status,
        linkedin_url: blank(contact.linkedin_url),
        is_primary: contact.is_primary,
        do_not_contact: contact.do_not_contact,
        notes: blank(contact.notes),
      })),
    },
  };
}

/** Count links in a message body (used later by draft checks; kept here for reuse). */
export function countLinks(text: string): number {
  return (text.match(/https?:\/\/\S+|www\.\S+/gi) || []).length;
}

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return withTime
    ? date.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

/** True when the date falls on or before the end of the given local day. */
export function isDue(iso: string | null | undefined, now: Date = new Date()): boolean {
  if (!iso) return false;
  const end = new Date(now);
  end.setHours(23, 59, 59, 999);
  return new Date(iso).getTime() <= end.getTime();
}

// ------------------------------------------------------------------ drafts

export const LINKEDIN_NOTE_LIMIT = 200;

export const WARNING_LABELS: Record<string, string> = {
  note_too_long: `LinkedIn note is longer than ${LINKEDIN_NOTE_LIMIT} characters`,
  missing_subject: "Email has no subject",
  empty_body: "Message is empty",
  multiple_links: "More than one link",
  opt_out_added: "Opt-out line was missing and has been added",
  subject_length: "Subject should be 2–5 words",
  links_in_note: "LinkedIn note should not contain links",
  self_description: "Describes us as small, solo or a team; we are “a web development studio”",
  word_count: "Initial email should be 50–125 words",
  humanize_failed: "Humanize pass failed; this is the original draft",
  humanize_rejected: "Humanize pass changed facts, links or length; the original draft was kept",
  dashes: "Contains a long or medium dash (— or –)",
  sign_off: "Contains a formal closing (Best regards, Cheers, Thanks in advance…)",
  emoji: "Contains emoji",
  markdown: "Contains markdown, bold text or a list",
  subject_terms: "Subject uses partnership jargon (white-label, referral) or our company name",
  first_line: "First line should be one sentence of at most 20 words, a reaction to a detail; no retelling, quotes, “works because” or “stands out because”",
};

const BANNED_PREFIX = "banned_phrase:";

/** A Date as the value of <input type="datetime-local"> in the browser's timezone. */
export function toDateTimeLocal(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Body for POST /messages/{id}/mark-sent; null when the form is not complete. */
export function markSentPayload(channel: string, localDateTime: string, fromAddress: string): { sent_at: string; from_address: string | null } | null {
  const when = new Date(localDateTime);
  if (!localDateTime || Number.isNaN(when.getTime())) return null;
  const from = fromAddress.trim();
  if (channel === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(from)) return null;
  return { sent_at: when.toISOString(), from_address: channel === "email" ? from : null };
}

/** Readable text for a warning code; banned phrases carry the phrase: "banned_phrase:leverage". */
export function warningLabel(warning: string): string {
  if (warning.startsWith(BANNED_PREFIX)) return `Contains the banned phrase “${warning.slice(BANNED_PREFIX.length)}”`;
  return WARNING_LABELS[warning] || warning;
}

/** Banned phrases from the settings textarea: one per line, trimmed, without duplicates (case ignored). */
export function parseBannedPhrases(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const line of text.split("\n")) {
    const phrase = line.replace(/\s+/g, " ").trim();
    if (!phrase || seen.has(phrase.toLowerCase())) continue;
    seen.add(phrase.toLowerCase());
    out.push(phrase);
  }
  return out;
}

export const BLOCKING_WARNINGS = ["note_too_long", "missing_subject", "empty_body"];

export function isBlocking(warnings: string[]): boolean {
  return warnings.some((warning) => BLOCKING_WARNINGS.includes(warning));
}

export const PROVIDER_LABELS: Record<string, string> = { cursor: "Cursor", claude_code: "Claude Code" };

export type GenerateForm = {
  channels: string[];
  steps: string[];
  contacts: "primary" | "all";
  variants: number;
  provider: string;
  /** Empty: the per channel+step defaults from settings. */
  model: string;
  /** "auto", "all" or a partnership model key. */
  offer: string;
  skip_without_description: boolean;
};

export function defaultGenerateForm(provider = "cursor"): GenerateForm {
  return { channels: ["email"], steps: ["initial"], contacts: "primary", variants: 1, provider, model: "", offer: "auto", skip_without_description: true };
}

/** Claude Code runs only with these aliases (passed as --model). */
export const CLAUDE_MODELS = ["haiku", "sonnet", "opus"];

export const MODEL_SLOTS = ["email_initial", "email_follow_up", "linkedin_note", "linkedin_dm"];

export const MODEL_SLOT_LABELS: Record<string, string> = {
  email_initial: "Email · initial",
  email_follow_up: "Email · follow-ups",
  linkedin_note: "LinkedIn note",
  linkedin_dm: "LinkedIn DM",
};

/** Same mapping as the backend: follow-ups of one channel share a slot. */
export function modelSlot(channel: string, step: string): string {
  if (channel === "email") return step === "initial" ? "email_initial" : "email_follow_up";
  return channel;
}

/** Slots the form will generate, in display order. */
export function plannedSlots(form: Pick<GenerateForm, "channels" | "steps">): string[] {
  const slots = new Set<string>();
  for (const channel of form.channels) {
    for (const step of form.steps) {
      if (channel === "linkedin_note" && step !== "initial") continue;
      slots.add(modelSlot(channel, step));
    }
  }
  return MODEL_SLOTS.filter((slot) => slots.has(slot));
}

/** Model each planned slot will use: dialog choice, then settings default, then the agent configuration's model. */
export function effectiveModels(
  form: Pick<GenerateForm, "channels" | "steps" | "model">,
  defaults: Record<string, string> | undefined,
  configurationModel: string | null | undefined,
): { slot: string; model: string | null; source: "dialog" | "settings" | "configuration" | "none" }[] {
  return plannedSlots(form).map((slot) => {
    if (form.model) return { slot, model: form.model, source: "dialog" };
    const fromSettings = defaults?.[slot];
    if (fromSettings) return { slot, model: fromSettings, source: "settings" };
    if (configurationModel) return { slot, model: configurationModel, source: "configuration" };
    return { slot, model: null, source: "none" };
  });
}

/** Rough number of agent calls, shown before starting a batch. */
export function estimateCalls(form: GenerateForm, agencies: number, contactsPerAgency = 1): number {
  let perContact = 0;
  for (const channel of form.channels) {
    perContact += channel === "linkedin_note" ? (form.steps.includes("initial") ? 1 : 0) : form.steps.length;
  }
  return perContact * agencies * (form.contacts === "all" ? contactsPerAgency : 1);
}

export function generateFormError(form: GenerateForm): string | null {
  if (form.channels.length === 0) return "Choose at least one channel.";
  if (form.steps.length === 0) return "Choose at least one step.";
  if (form.channels.length === 1 && form.channels[0] === "linkedin_note" && !form.steps.includes("initial")) {
    return "A LinkedIn connection note only has an initial step.";
  }
  if (form.variants < 1 || form.variants > 3) return "Variants must be 1–3.";
  if (form.provider === "claude_code" && form.model && !CLAUDE_MODELS.includes(form.model)) {
    return "Claude Code runs only with haiku, sonnet or opus.";
  }
  return null;
}

/** Claude Code never starts without a model; list the slots that have none. */
export function missingModelError(
  form: GenerateForm,
  defaults: Record<string, string> | undefined,
  configurationModel: string | null | undefined,
): string | null {
  if (form.provider !== "claude_code") return null;
  const missing = effectiveModels(form, defaults, configurationModel).filter((item) => !item.model);
  if (!missing.length) return null;
  return `Choose a model: none set for ${missing.map((item) => MODEL_SLOT_LABELS[item.slot]).join(", ")}. Pick one here or set defaults in Settings → Partner Outreach.`;
}


// ---------------------------------------------------------------- partnership models

export const PARTNERSHIP_UNKNOWN = "unknown";

type ModelRef = { key: string; name: string; enabled?: boolean };

/** Display name for a partnership key; removed models show their key. */
export function partnershipLabel(key: string, models: ModelRef[] | undefined): string {
  if (key === PARTNERSHIP_UNKNOWN) return "Unknown";
  return models?.find((item) => item.key === key)?.name ?? key;
}

/** Toggle a key in the agency's interest; "unknown" and real formats exclude each other. */
export function toggleInterest(current: string[], key: string, on: boolean): string[] {
  if (!on) return current.filter((item) => item !== key);
  if (key === PARTNERSHIP_UNKNOWN) return [PARTNERSHIP_UNKNOWN];
  return [...current.filter((item) => item !== PARTNERSHIP_UNKNOWN && item !== key), key];
}

/** Placeholders like {{percent}} used in terms. */
export function termPlaceholders(terms: string): string[] {
  return Array.from(new Set(Array.from(terms.matchAll(/\{\{\s*(\w+)\s*\}\}/g), (m) => m[1])));
}

/** Terms with {{params}} filled in, as the agent will see them. */
export function renderTerms(terms: string, params: Record<string, number>): string {
  return terms.replace(/\{\{\s*(\w+)\s*\}\}/g, (whole, name: string) => (name in params ? String(params[name]) : whole));
}

/** Problems that the backend would reject, shown before saving. */
export function partnershipModelsError(models: { key: string; name: string; description: string; terms: string; params: Record<string, number> }[]): string | null {
  const seen = new Set<string>();
  for (const model of models) {
    if (!/^[a-z][a-z0-9_]{1,31}$/.test(model.key)) return `Key “${model.key}”: 2–32 lowercase letters, digits or _.`;
    if (["unknown", "auto", "all"].includes(model.key)) return `Key “${model.key}” is reserved.`;
    if (seen.has(model.key)) return `Duplicate key “${model.key}”.`;
    seen.add(model.key);
    if (!model.name.trim()) return `${model.key}: name is required.`;
    if (!model.description.trim()) return `${model.key}: description is required.`;
    const missing = termPlaceholders(model.terms).filter((name) => !(name in model.params));
    if (missing.length) return `${model.key}: terms use {{${missing.join("}}, {{")}}} without a value.`;
  }
  return null;
}

export function moveItem<T>(list: T[], index: number, delta: number): T[] {
  const target = index + delta;
  if (target < 0 || target >= list.length) return list;
  const next = [...list];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}
