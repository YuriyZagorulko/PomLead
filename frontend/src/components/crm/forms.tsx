"use client";

import { Lookup } from "@/lib/crm";
import {
  CompanyFormState,
  EMAIL_STATUS_OPTIONS,
  IDENTIFICATION_OPTIONS,
  PersonFormState,
  ProjectFormState,
  SourceDraft,
  emailStatusForAddress,
} from "@/lib/crm-logic";
import { Field, LookupSelect, SourceEditor } from "@/components/crm/ui";

function setSources(sources: SourceDraft[], onChange: (sources: SourceDraft[]) => void) {
  return <SourceEditor sources={sources} onChange={onChange} />;
}

function IdentificationSelect({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Identification" hint="Research identification. It does not review or confirm the CRM record.">
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {IDENTIFICATION_OPTIONS.map((item) => (
          <option key={item.value} value={item.value}>{item.label}</option>
        ))}
      </select>
    </Field>
  );
}

function EmailStatusSelect({
  address,
  value,
  onChange,
}: {
  address: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const filled = Boolean(address.trim());
  return (
    <Field label="Email verification" hint="Unknown is the default for an address. Valid is never assumed.">
      <select value={filled ? value : "not_found"} onChange={(event) => onChange(event.target.value)}>
        {EMAIL_STATUS_OPTIONS.map((item) => (
          <option key={item.value} value={item.value} disabled={filled ? item.value === "not_found" : item.value !== "not_found"}>
            {item.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function CompanyIdentity({
  form,
  onChange,
  companyTypes,
  industries,
  currentType,
  currentIndustry,
}: {
  form: CompanyFormState;
  onChange: (form: CompanyFormState) => void;
  companyTypes: Lookup[];
  industries: Lookup[];
  currentType?: Lookup | null;
  currentIndustry?: Lookup | null;
}) {
  const set = (patch: Partial<CompanyFormState>) => onChange({ ...form, ...patch });
  return (
    <>
      <section className="card section-anchor" id="overview">
        <h2>Overview</h2>
        <div className="form-grid">
          <Field label="Name">
            <input value={form.name} onChange={(event) => set({ name: event.target.value })} required />
          </Field>
          <Field label="Company type">
            <LookupSelect value={form.company_type_id} onChange={(company_type_id) => set({ company_type_id })} options={companyTypes} current={currentType} placeholder="Select type" />
          </Field>
          <Field label="Industry">
            <LookupSelect value={form.industry_id} onChange={(industry_id) => set({ industry_id })} options={industries} current={currentIndustry} placeholder="Select industry" />
          </Field>
          <Field label="Country">
            <input value={form.country} onChange={(event) => set({ country: event.target.value })} />
          </Field>
          <Field label="City">
            <input value={form.city} onChange={(event) => set({ city: event.target.value })} />
          </Field>
          <Field label="Founded year">
            <input value={form.founded_year} onChange={(event) => set({ founded_year: event.target.value })} inputMode="numeric" />
          </Field>
          <Field label="Employee count">
            <input value={form.employee_count} onChange={(event) => set({ employee_count: event.target.value })} inputMode="numeric" />
          </Field>
          <Field label="Employee range">
            <input value={form.employee_range} onChange={(event) => set({ employee_range: event.target.value })} placeholder="11-50" />
          </Field>
          <Field label="Website">
            <input value={form.website} onChange={(event) => set({ website: event.target.value })} placeholder="https://" />
          </Field>
          <Field label="LinkedIn">
            <input value={form.linkedin_url} onChange={(event) => set({ linkedin_url: event.target.value })} placeholder="https://" />
          </Field>
          <Field label="Source">
            <input value={form.source} onChange={(event) => set({ source: event.target.value })} />
          </Field>
          <Field label="Record review" hint="Confirmed means someone checked the record. An email address is not confirmation.">
            <select value={form.data_status} onChange={(event) => set({ data_status: event.target.value })}>
              <option value="unconfirmed">Unconfirmed</option>
              <option value="confirmed">Confirmed</option>
            </select>
          </Field>
          <IdentificationSelect value={form.identification_status} onChange={(identification_status) => set({ identification_status })} />
        </div>
      </section>
      <section className="card section-anchor" id="description">
        <h2>Description</h2>
        <textarea className="tall" value={form.description} onChange={(event) => set({ description: event.target.value })} />
      </section>
      <section className="card section-anchor" id="business">
        <h2>Business information</h2>
        <Field label="What the company does">
          <textarea className="tall" value={form.business_activity} onChange={(event) => set({ business_activity: event.target.value })} />
        </Field>
      </section>
      <section className="card section-anchor" id="contact">
        <h2>Contact information</h2>
        <div className="form-grid">
          <Field label="General email" hint="Format is checked. Delivery is not verified.">
            <input
              value={form.general_email}
              onChange={(event) => {
                const general_email = event.target.value;
                set({ general_email, general_email_status: emailStatusForAddress(general_email, form.general_email_status) });
              }}
            />
          </Field>
          <EmailStatusSelect address={form.general_email} value={form.general_email_status} onChange={(general_email_status) => set({ general_email_status })} />
          <Field label="Phone">
            <input value={form.phone} onChange={(event) => set({ phone: event.target.value })} />
          </Field>
        </div>
        <Field label="Additional emails" hint="One address per line. Add | valid, invalid, catch_all, or unknown when a status is known.">
          <textarea value={form.additional_emails} onChange={(event) => set({ additional_emails: event.target.value })} />
        </Field>
      </section>
    </>
  );
}

export function CompanyExtras({ form, onChange }: { form: CompanyFormState; onChange: (form: CompanyFormState) => void }) {
  return (
    <>
      <section className="card section-anchor" id="sources">
        <h2>Sources</h2>
        {setSources(form.sources, (sources) => onChange({ ...form, sources }))}
      </section>
      <section className="card section-anchor" id="notes">
        <h2>Notes</h2>
        <textarea className="tall" value={form.notes} onChange={(event) => onChange({ ...form, notes: event.target.value })} />
      </section>
    </>
  );
}

export function ProjectIdentity({
  form,
  onChange,
  projectTypes,
  industries,
  statuses,
  currentType,
  currentIndustry,
  currentStatus,
}: {
  form: ProjectFormState;
  onChange: (form: ProjectFormState) => void;
  projectTypes: Lookup[];
  industries: Lookup[];
  statuses: Lookup[];
  currentType?: Lookup | null;
  currentIndustry?: Lookup | null;
  currentStatus?: Lookup | null;
}) {
  const set = (patch: Partial<ProjectFormState>) => onChange({ ...form, ...patch });
  return (
    <>
      <section className="card section-anchor" id="overview">
        <h2>Overview</h2>
        <div className="form-grid">
          <Field label="Name">
            <input value={form.name} onChange={(event) => set({ name: event.target.value })} required />
          </Field>
          <Field label="Project type">
            <LookupSelect value={form.project_type_id} onChange={(project_type_id) => set({ project_type_id })} options={projectTypes} current={currentType} placeholder="Select type" />
          </Field>
          <Field label="Industry">
            <LookupSelect value={form.industry_id} onChange={(industry_id) => set({ industry_id })} options={industries} current={currentIndustry} placeholder="Select industry" />
          </Field>
          <Field label="Status">
            <LookupSelect value={form.status_id} onChange={(status_id) => set({ status_id })} options={statuses} current={currentStatus} placeholder="Select status" />
          </Field>
          <Field label="Website">
            <input value={form.website} onChange={(event) => set({ website: event.target.value })} placeholder="https://" />
          </Field>
          <Field label="Launch date">
            <input type="date" value={form.launch_date} onChange={(event) => set({ launch_date: event.target.value })} />
          </Field>
          <Field label="LinkedIn">
            <input value={form.linkedin_url} onChange={(event) => set({ linkedin_url: event.target.value })} placeholder="https://" />
          </Field>
          <Field label="Source">
            <input value={form.source} onChange={(event) => set({ source: event.target.value })} />
          </Field>
          <Field label="Record review" hint="Confirmed means someone checked the record.">
            <select value={form.data_status} onChange={(event) => set({ data_status: event.target.value })}>
              <option value="unconfirmed">Unconfirmed</option>
              <option value="confirmed">Confirmed</option>
            </select>
          </Field>
          <IdentificationSelect value={form.identification_status} onChange={(identification_status) => set({ identification_status })} />
        </div>
      </section>
      <section className="card section-anchor" id="description">
        <h2>Detailed description</h2>
        <textarea className="tall" value={form.description} onChange={(event) => set({ description: event.target.value })} />
      </section>
    </>
  );
}

export function ProjectExtras({ form, onChange }: { form: ProjectFormState; onChange: (form: ProjectFormState) => void }) {
  return (
    <>
      <section className="card section-anchor" id="technologies">
        <h2>Technologies</h2>
        <Field label="Technologies" hint="One technology per line.">
          <textarea value={form.technologies} onChange={(event) => onChange({ ...form, technologies: event.target.value })} />
        </Field>
      </section>
      <section className="card section-anchor" id="sources">
        <h2>Sources</h2>
        {setSources(form.sources, (sources) => onChange({ ...form, sources }))}
      </section>
      <section className="card section-anchor" id="notes">
        <h2>Notes</h2>
        <textarea className="tall" value={form.notes} onChange={(event) => onChange({ ...form, notes: event.target.value })} />
      </section>
    </>
  );
}

export function PersonIdentity({ form, onChange }: { form: PersonFormState; onChange: (form: PersonFormState) => void }) {
  const set = (patch: Partial<PersonFormState>) => onChange({ ...form, ...patch });
  return (
    <>
      <section className="card section-anchor" id="overview">
        <h2>Overview</h2>
        <div className="form-grid">
          <Field label="First name">
            <input value={form.first_name} onChange={(event) => set({ first_name: event.target.value })} />
          </Field>
          <Field label="Last name">
            <input value={form.last_name} onChange={(event) => set({ last_name: event.target.value })} />
          </Field>
          <Field label="Full name" hint="Used for search. Leave blank to build it from first and last name.">
            <input value={form.full_name} onChange={(event) => set({ full_name: event.target.value })} />
          </Field>
          <Field label="Job title">
            <input value={form.job_title} onChange={(event) => set({ job_title: event.target.value })} />
          </Field>
          <Field label="Country">
            <input value={form.country} onChange={(event) => set({ country: event.target.value })} />
          </Field>
          <Field label="City">
            <input value={form.city} onChange={(event) => set({ city: event.target.value })} />
          </Field>
          <Field label="Source">
            <input value={form.source} onChange={(event) => set({ source: event.target.value })} />
          </Field>
          <Field label="Record review" hint="Confirmed means someone checked the record. An email address is not confirmation.">
            <select value={form.data_status} onChange={(event) => set({ data_status: event.target.value })}>
              <option value="unconfirmed">Unconfirmed</option>
              <option value="confirmed">Confirmed</option>
            </select>
          </Field>
        </div>
      </section>
      <section className="card section-anchor" id="description">
        <h2>Description</h2>
        <textarea className="tall" value={form.description} onChange={(event) => set({ description: event.target.value })} />
      </section>
      <section className="card section-anchor" id="professional">
        <h2>Professional information</h2>
        <Field label="Responsibilities">
          <textarea className="tall" value={form.responsibilities} onChange={(event) => set({ responsibilities: event.target.value })} />
        </Field>
      </section>
      <section className="card section-anchor" id="contact">
        <h2>Contact information</h2>
        <div className="form-grid">
          <Field label="Primary email" hint="Format is checked. Delivery is not verified.">
            <input
              value={form.primary_email}
              onChange={(event) => {
                const primary_email = event.target.value;
                set({ primary_email, primary_email_status: emailStatusForAddress(primary_email, form.primary_email_status) });
              }}
            />
          </Field>
          <EmailStatusSelect address={form.primary_email} value={form.primary_email_status} onChange={(primary_email_status) => set({ primary_email_status })} />
          <Field label="Phone">
            <input value={form.phone} onChange={(event) => set({ phone: event.target.value })} />
          </Field>
          <Field label="LinkedIn">
            <input value={form.linkedin_url} onChange={(event) => set({ linkedin_url: event.target.value })} placeholder="https://" />
          </Field>
        </div>
        <Field label="Additional emails" hint="One address per line. Add | valid, invalid, catch_all, or unknown when a status is known.">
          <textarea value={form.additional_emails} onChange={(event) => set({ additional_emails: event.target.value })} />
        </Field>
      </section>
    </>
  );
}

export function PersonExtras({ form, onChange }: { form: PersonFormState; onChange: (form: PersonFormState) => void }) {
  return (
    <>
      <section className="card section-anchor" id="sources">
        <h2>Sources</h2>
        {setSources(form.sources, (sources) => onChange({ ...form, sources }))}
      </section>
      <section className="card section-anchor" id="notes">
        <h2>Notes</h2>
        <textarea className="tall" value={form.notes} onChange={(event) => onChange({ ...form, notes: event.target.value })} />
      </section>
    </>
  );
}
