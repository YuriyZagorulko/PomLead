"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Modal } from "@/components/crm/ui";
import { useJobPoll } from "@/components/partner/useJobPoll";
import { apiFetch } from "@/lib/api";
import { GenerationJob, PARTNER_API, PartnerSettings, ProviderModels, jobFinished } from "@/lib/partner";
import {
  CHANNEL_LABELS,
  GenerateForm,
  MODEL_SLOT_LABELS,
  PROVIDER_LABELS,
  STEP_LABELS,
  defaultGenerateForm,
  effectiveModels,
  estimateCalls,
  generateFormError,
  missingModelError,
} from "@/lib/partner-logic";

type Preview = {
  total: number;
  without_description: number;
  blocked_stage: number;
  to_process: number;
  emails_to_contact?: number;
  emails_to_general?: number;
  emails_without_address?: number;
};

const CHANNELS = ["email", "linkedin_note", "linkedin_dm"];
const OFFER_HINTS: Record<string, string> = {
  auto: "Leads with the agency's stated interest; otherwise the agent picks the lead format from its profile.",
  all: "All enabled formats as equals, in settings order.",
};
const MODEL_SOURCE_LABELS: Record<string, string> = { dialog: "chosen here", settings: "settings", configuration: "agent config" };
const STEPS = ["initial", "follow_up_1", "follow_up_2"];

function emailPreviewText(preview: Preview): string {
  const parts: string[] = [];
  if (preview.emails_to_general) {
    parts.push(` ${preview.emails_to_general} ${preview.emails_to_general === 1 ? "email goes" : "emails go"} to the agency's general address (greeting the contact by name, or “Hi there”).`);
  }
  if (preview.emails_without_address) {
    parts.push(` ${preview.emails_without_address} without any email address: no email for them.`);
  }
  return parts.join("");
}

export function JobProgress({ job }: { job: GenerationJob }) {
  const finished = jobFinished(job);
  const percent = job.total ? Math.round((job.done / job.total) * 100) : 100;
  const problems = job.items.filter((item) => item.errors.length || item.status === "failed" || item.status === "partial");
  const skipped = job.items.filter((item) => item.status === "skipped");
  return (
    <div className="job-progress">
      <div className="job-progress-head">
        <strong>
          {finished ? (job.status === "failed" ? "Finished with errors" : "Done") : job.status === "queued" ? "Queued…" : "Generating…"}
        </strong>
        <span>
          {job.done} of {job.total} agencies · {job.messages_created} drafts
          {job.failed ? ` · ${job.failed} with errors` : ""}
          {job.cost_usd ? ` · $${job.cost_usd.toFixed(4)}` : ""}
        </span>
      </div>
      <div className="progress-bar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <div className={`progress-fill${job.failed ? " has-errors" : ""}`} style={{ width: `${percent}%` }} />
      </div>
      {job.error && finished ? <p className="field-error">{job.error}</p> : null}
      {problems.length ? (
        <details open={finished}>
          <summary>{problems.length} {problems.length === 1 ? "agency" : "agencies"} with errors</summary>
          <ul className="job-errors">
            {problems.map((item) => (
              <li key={item.agency_id}>
                <strong>{item.name}</strong>: {item.errors.join("; ") || item.status}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {skipped.length ? (
        <details>
          <summary>{skipped.length} skipped</summary>
          <ul className="job-errors">
            {skipped.map((item) => (
              <li key={item.agency_id}>
                <strong>{item.name}</strong>: {item.reason || "skipped"}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

export function GenerateModal({
  agencyIds,
  onClose,
  onFinished,
}: {
  agencyIds: number[];
  onClose: () => void;
  onFinished?: (job: GenerationJob) => void;
}) {
  const [form, setForm] = useState<GenerateForm>(defaultGenerateForm());
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [started, setStarted] = useState<GenerationJob | null>(null);
  const [settings, setSettings] = useState<PartnerSettings | null>(null);
  const [providerModels, setProviderModels] = useState<ProviderModels[] | null>(null);
  const { job, error: pollError } = useJobPoll(started, onFinished);

  useEffect(() => {
    apiFetch<PartnerSettings>(`${PARTNER_API}/settings`)
      .then((loaded) => {
        setSettings(loaded);
        setForm((current) => ({ ...current, provider: loaded.default_provider || "cursor" }));
      })
      .catch(() => undefined);
    apiFetch<ProviderModels[]>(`${PARTNER_API}/models`)
      .then(setProviderModels)
      .catch(() => setProviderModels([]));
  }, []);

  const enabledFormats = (settings?.partnership_models ?? []).filter((model) => model.enabled);
  const agentModels = providerModels?.find((item) => item.provider === form.provider) ?? null;
  const slotDefaults = settings?.default_models?.[form.provider];
  const planned = effectiveModels(form, slotDefaults, agentModels?.configuration_model);

  useEffect(() => {
    apiFetch<Preview>(`${PARTNER_API}/generation/preview`, {
      method: "POST",
      body: JSON.stringify({ agency_ids: agencyIds, skip_without_description: form.skip_without_description, contacts: form.contacts }),
    })
      .then(setPreview)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not check the selection"));
  }, [agencyIds, form.skip_without_description, form.contacts]);

  function toggle(list: string[], value: string, on: boolean): string[] {
    return on ? [...list, value] : list.filter((item) => item !== value);
  }

  async function start() {
    const problem = generateFormError(form) || missingModelError(form, slotDefaults, agentModels?.configuration_model);
    if (problem) {
      setError(problem);
      return;
    }
    setStarting(true);
    setError(null);
    try {
      const created = await apiFetch<GenerationJob>(`${PARTNER_API}/generation-jobs`, {
        method: "POST",
        body: JSON.stringify({ agency_ids: agencyIds, ...form }),
      });
      setStarted(created);
      if (jobFinished(created)) onFinished?.(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start generation");
    } finally {
      setStarting(false);
    }
  }

  const calls = preview ? estimateCalls(form, preview.to_process) : 0;

  return (
    <Modal title={`Generate messages · ${agencyIds.length} ${agencyIds.length === 1 ? "agency" : "agencies"}`} onClose={onClose}>
      {error ? <div className="error-banner">{error}</div> : null}
      {pollError ? <div className="error-banner">{pollError}</div> : null}
      {job ? (
        <>
          <JobProgress job={job} />
          <div className="form-actions">
            {jobFinished(job) && job.messages_created ? (
              <Link className="btn" href="/partner-agencies/drafts">
                Review drafts
              </Link>
            ) : null}
            <button type="button" className="btn secondary" onClick={onClose}>
              {jobFinished(job) ? "Close" : "Hide (keeps running)"}
            </button>
          </div>
        </>
      ) : (
        <div className="generate-form">
          <div className="generate-grid">
            <fieldset>
              <legend>Channels</legend>
              {CHANNELS.map((channel) => (
                <label key={channel} className="check-row">
                  <input
                    type="checkbox"
                    checked={form.channels.includes(channel)}
                    onChange={(e) => setForm({ ...form, channels: toggle(form.channels, channel, e.target.checked) })}
                  />
                  {CHANNEL_LABELS[channel]}
                </label>
              ))}
            </fieldset>
            <fieldset>
              <legend>Steps</legend>
              {STEPS.map((step) => (
                <label key={step} className="check-row">
                  <input
                    type="checkbox"
                    checked={form.steps.includes(step)}
                    onChange={(e) => setForm({ ...form, steps: toggle(form.steps, step, e.target.checked) })}
                  />
                  {STEP_LABELS[step]}
                </label>
              ))}
              <span className="field-hint">A connection note is generated for the initial step only.</span>
            </fieldset>
            <fieldset>
              <legend>Contacts</legend>
              <label className="check-row">
                <input type="radio" name="gen-contacts" checked={form.contacts === "primary"} onChange={() => setForm({ ...form, contacts: "primary" })} />
                Primary contact only
              </label>
              <label className="check-row">
                <input type="radio" name="gen-contacts" checked={form.contacts === "all"} onChange={() => setForm({ ...form, contacts: "all" })} />
                All contacts
              </label>
              <span className="field-hint">Contacts marked “do not contact” are always skipped.</span>
            </fieldset>
            <fieldset>
              <legend>Agent</legend>
              {Object.entries(PROVIDER_LABELS).map(([value, label]) => (
                <label key={value} className="check-row">
                  <input type="radio" name="gen-provider" checked={form.provider === value} onChange={() => setForm({ ...form, provider: value, model: "" })} />
                  {label}
                </label>
              ))}
              <label className="form-field">
                Model
                <select className="input-control" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })}>
                  <option value="">From settings</option>
                  {(agentModels?.models ?? []).map((model) => (
                    <option key={model.id} value={model.id}>{model.name === model.id ? model.id : `${model.name}`}</option>
                  ))}
                </select>
                {providerModels === null ? <span className="field-hint">Loading models…</span> : null}
                {agentModels?.error ? <span className="field-hint">Model list unavailable: {agentModels.error}</span> : null}
              </label>
              <label className="form-field">
                Offer
                <select className="input-control" value={form.offer} onChange={(e) => setForm({ ...form, offer: e.target.value })}>
                  <option value="auto">Auto</option>
                  <option value="all">All models</option>
                  {enabledFormats.map((model) => <option key={model.key} value={model.key}>{model.name} only</option>)}
                </select>
                <span className="field-hint">{OFFER_HINTS[form.offer] ?? "Only this format is mentioned."}</span>
              </label>
              <label className="form-field">
                Variants per message
                <select className="input-control" value={form.variants} onChange={(e) => setForm({ ...form, variants: Number(e.target.value) })}>
                  {[1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
            </fieldset>
          </div>
          <label className="check-row">
            <input
              type="checkbox"
              checked={form.skip_without_description}
              onChange={(e) => setForm({ ...form, skip_without_description: e.target.checked })}
            />
            Skip agencies without a description
          </label>
          {planned.length ? (
            <div className="field-hint model-plan">
              Models:{" "}
              {planned.map((item, index) => (
                <span key={item.slot}>
                  {index ? " · " : ""}
                  {MODEL_SLOT_LABELS[item.slot]} — {item.model ? <strong>{item.model}</strong> : <strong className="model-missing">not set</strong>}
                  {item.model ? ` (${MODEL_SOURCE_LABELS[item.source]})` : ""}
                </span>
              ))}
            </div>
          ) : null}
          {preview ? (
            <div className={preview.to_process < preview.total ? "notice-banner" : "field-hint"}>
              {preview.to_process} of {preview.total} will be processed.
              {form.skip_without_description && preview.without_description
                ? ` ${preview.without_description} skipped: no description.`
                : !form.skip_without_description && preview.without_description
                  ? ` ${preview.without_description} have no description; their messages will be generic.`
                  : ""}
              {preview.blocked_stage ? ` ${preview.blocked_stage} skipped: stage is “not interested” or “do not contact”.` : ""}
              {calls ? ` About ${calls} agent ${calls === 1 ? "call" : "calls"}.` : ""}
              {form.channels.includes("email") ? emailPreviewText(preview) : ""}
            </div>
          ) : null}
          <div className="form-actions">
            <button type="button" className="btn" disabled={starting || !preview || preview.to_process === 0} onClick={start}>
              {starting ? "Starting…" : "Generate drafts"}
            </button>
            <button type="button" className="btn secondary" onClick={onClose}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}
