"use client";

import { FormEvent } from "react";
import { Field } from "@/components/crm/ui";
import { MarkdownEditor } from "@/components/partner/Markdown";
import {
  AgencyForm as AgencyFormState,
  CONTACT_ROLES,
  ContactForm,
  EMAIL_STATUSES,
  PLATFORMS,
  PRIORITIES,
  SIZE_RANGES,
  SOURCES,
  STAGES,
  emailOverrideWarning,
  emptyContact,
  withCountry,
} from "@/lib/partner-logic";
import { PartnerMeta } from "@/lib/partner";

export function AgencyForm({
  form,
  onChange,
  meta,
  onSubmit,
  submitLabel,
  busy,
}: {
  form: AgencyFormState;
  onChange: (form: AgencyFormState) => void;
  meta: PartnerMeta | null;
  onSubmit: () => void;
  submitLabel: string;
  busy?: boolean;
}) {
  const restricted = meta?.restricted_email_countries || [];
  const timezones = meta?.country_timezones || {};
  const set = <K extends keyof AgencyFormState>(key: K, value: AgencyFormState[K]) => onChange({ ...form, [key]: value });
  const warning = emailOverrideWarning(form.country, form.email_outreach_allowed, restricted);

  function setContact(index: number, patch: Partial<ContactForm>) {
    let contacts = form.contacts.map((contact, i) => (i === index ? { ...contact, ...patch } : contact));
    if (patch.is_primary) contacts = contacts.map((contact, i) => ({ ...contact, is_primary: i === index }));
    onChange({ ...form, contacts });
  }

  function removeContact(index: number) {
    const removed = form.contacts[index];
    let contacts = form.contacts.filter((_, i) => i !== index);
    if (removed?.is_primary && contacts.length) contacts = contacts.map((contact, i) => ({ ...contact, is_primary: i === 0 }));
    onChange({ ...form, contacts });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form onSubmit={submit} className="agency-form">
      <h3 className="form-section-title">Agency</h3>
      <div className="form-grid">
        <Field label="Name *">
          <input className="input-control" required value={form.name} onChange={(e) => set("name", e.target.value)} />
        </Field>
        <Field label="Website *">
          <input className="input-control" required placeholder="https://agency.com" value={form.website} onChange={(e) => set("website", e.target.value)} />
        </Field>
        <Field label="Country (ISO-2)" hint="Sets the timezone and email default">
          <input
            className="input-control"
            maxLength={2}
            placeholder="US"
            value={form.country}
            onChange={(e) => onChange(withCountry(form, e.target.value.toUpperCase(), timezones, restricted))}
          />
        </Field>
        <Field label="City">
          <input className="input-control" value={form.city} onChange={(e) => set("city", e.target.value)} />
        </Field>
        <Field label="Timezone (IANA)">
          <input className="input-control" placeholder="America/New_York" value={form.timezone} onChange={(e) => set("timezone", e.target.value)} />
        </Field>
        <Field label="Team size">
          <select className="input-control" value={form.size_range} onChange={(e) => set("size_range", e.target.value)}>
            <option value="">—</option>
            {SIZE_RANGES.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </Field>
        <Field label="Source">
          <select className="input-control" value={form.source} onChange={(e) => set("source", e.target.value)}>
            <option value="">—</option>
            {SOURCES.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </Field>
        <Field label="Priority">
          <select className="input-control" value={form.priority} onChange={(e) => set("priority", e.target.value)}>
            <option value="">—</option>
            {PRIORITIES.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </Field>
        <Field label="Stage">
          <select className="input-control" value={form.stage} onChange={(e) => set("stage", e.target.value)}>
            {STAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </Field>
        <Field label="Next action">
          <input className="input-control" type="datetime-local" value={form.next_action_at} onChange={(e) => set("next_action_at", e.target.value)} />
        </Field>
        <Field label="Clutch URL">
          <input className="input-control" value={form.clutch_url} onChange={(e) => set("clutch_url", e.target.value)} />
        </Field>
        <Field label="LinkedIn company URL">
          <input className="input-control" value={form.linkedin_company_url} onChange={(e) => set("linkedin_company_url", e.target.value)} />
        </Field>
        <Field label="General email" hint="info@, hello@ …">
          <input className="input-control" type="email" value={form.general_email} onChange={(e) => set("general_email", e.target.value)} />
        </Field>
        <Field label="Tags" hint="Comma-separated">
          <input className="input-control" value={form.tags} onChange={(e) => set("tags", e.target.value)} />
        </Field>
      </div>

      <div className="form-field">
        Platforms
        <div className="checkbox-row">
          {PLATFORMS.map((platform) => (
            <label key={platform} className="check-row">
              <input
                type="checkbox"
                checked={form.platforms.includes(platform)}
                onChange={(e) =>
                  set("platforms", e.target.checked ? [...form.platforms, platform] : form.platforms.filter((item) => item !== platform))
                }
              />
              {platform}
            </label>
          ))}
        </div>
      </div>

      <label className="check-row">
        <input
          type="checkbox"
          checked={form.email_outreach_allowed}
          onChange={(e) => onChange({ ...form, email_outreach_allowed: e.target.checked, email_outreach_touched: true })}
        />
        Email outreach allowed
      </label>
      {warning ? <div className="notice-banner">{warning}</div> : null}

      <Field label="Services" hint="What the agency does">
        <textarea className="input-control" rows={2} value={form.services} onChange={(e) => set("services", e.target.value)} />
      </Field>
      <Field label="Fit notes" hint="Why they fit: no in-house developers, open dev job, …">
        <textarea className="input-control" rows={2} value={form.fit_notes} onChange={(e) => set("fit_notes", e.target.value)} />
      </Field>
      <div className="form-field">
        Description (markdown)
        <span className="field-hint">Projects, clients, posts, launches. Messages are generated from this, so be specific.</span>
        <MarkdownEditor value={form.description} onChange={(value) => set("description", value)} rows={14} />
      </div>

      <h3 className="form-section-title">Contacts</h3>
      {form.contacts.length === 0 ? <p className="empty">No contacts yet.</p> : null}
      {form.contacts.map((contact, index) => (
        <div className="contact-editor" key={contact.id ?? `new-${index}`}>
          <div className="form-grid">
            <Field label="Full name *">
              <input className="input-control" value={contact.full_name} onChange={(e) => setContact(index, { full_name: e.target.value })} />
            </Field>
            <Field label="Role">
              <select className="input-control" value={contact.role} onChange={(e) => setContact(index, { role: e.target.value })}>
                {CONTACT_ROLES.map((role) => <option key={role} value={role}>{role}</option>)}
              </select>
            </Field>
            <Field label="Email">
              <input className="input-control" type="email" value={contact.email} onChange={(e) => setContact(index, { email: e.target.value })} />
            </Field>
            <Field label="Email status">
              <select className="input-control" value={contact.email_status} onChange={(e) => setContact(index, { email_status: e.target.value })}>
                {EMAIL_STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
              </select>
            </Field>
            <Field label="LinkedIn URL">
              <input className="input-control" value={contact.linkedin_url} onChange={(e) => setContact(index, { linkedin_url: e.target.value })} />
            </Field>
            <Field label="Notes">
              <input className="input-control" value={contact.notes} onChange={(e) => setContact(index, { notes: e.target.value })} />
            </Field>
          </div>
          <div className="row-actions">
            <label className="check-row">
              <input type="radio" name="primary-contact" checked={contact.is_primary} onChange={() => setContact(index, { is_primary: true })} />
              Primary
            </label>
            <label className="check-row">
              <input type="checkbox" checked={contact.do_not_contact} onChange={(e) => setContact(index, { do_not_contact: e.target.checked })} />
              Do not contact
            </label>
            <button type="button" className="btn secondary btn-sm" onClick={() => removeContact(index)}>
              Remove contact
            </button>
          </div>
        </div>
      ))}
      <button
        type="button"
        className="btn secondary btn-sm"
        onClick={() => onChange({ ...form, contacts: [...form.contacts, emptyContact(form.contacts.length === 0)] })}
      >
        Add contact
      </button>

      <div className="form-actions">
        <button type="submit" className="btn" disabled={busy}>
          {busy ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}
