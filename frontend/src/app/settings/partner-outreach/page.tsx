"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { PARTNER_API, PartnerSettings, ProviderModels } from "@/lib/partner";
import { PartnershipModelsEditor } from "@/components/partner/PartnershipModelsEditor";
import { CLAUDE_MODELS, MODEL_SLOTS, MODEL_SLOT_LABELS, PROVIDER_LABELS, parseBannedPhrases, partnershipModelsError } from "@/lib/partner-logic";

const OFFER_FIELDS: [string, string, string][] = [
  ["company_name", "Company name", "Pomvix"],
  ["sender_name", "Sender name", "Who signs the messages"],
  ["platforms_stack", "Platforms and stack", "WordPress, Webflow, Shopify, …"],
  ["agencies_page_url", "“For agencies” page URL", "https://…"],
  ["services_summary", "Short description of services", ""],
  ["pricing", "Price packages (optional)", "Leave empty to keep prices out of messages"],
];

const RULE_LABELS: [string, string][] = [
  ["email_initial", "Email · Initial"],
  ["email_follow_up_1", "Email · Follow-up 1"],
  ["email_follow_up_2", "Email · Follow-up 2"],
  ["linkedin_note", "LinkedIn connection note"],
  ["linkedin_dm", "LinkedIn DM"],
];

export default function PartnerOutreachSettingsPage() {
  const [settings, setSettings] = useState<PartnerSettings | null>(null);
  const [restricted, setRestricted] = useState("");
  const [banned, setBanned] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [providerModels, setProviderModels] = useState<ProviderModels[] | null>(null);

  function apply(data: PartnerSettings) {
    setSettings(data);
    setRestricted(data.restricted_email_countries.join(", "));
    setBanned(data.banned_phrases.join("\n"));
  }

  useEffect(() => {
    apiFetch<PartnerSettings>(`${PARTNER_API}/settings`)
      .then(apply)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load settings"));
    apiFetch<ProviderModels[]>(`${PARTNER_API}/models`)
      .then(setProviderModels)
      .catch(() => setProviderModels([]));
  }, []);

  if (!settings) {
    return error ? <div className="error-banner">{error}</div> : <p className="empty">Loading…</p>;
  }

  const set = <K extends keyof PartnerSettings>(key: K, value: PartnerSettings[K]) => setSettings({ ...settings, [key]: value });

  async function save() {
    if (!settings) return;
    const modelsProblem = partnershipModelsError(settings.partnership_models);
    if (modelsProblem) {
      setError(`Partnership models: ${modelsProblem}`);
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await apiFetch<PartnerSettings>(`${PARTNER_API}/settings`, {
        method: "PUT",
        body: JSON.stringify({
          restricted_email_countries: restricted.split(/[\s,;]+/).filter(Boolean),
          default_provider: settings.default_provider,
          generation_concurrency: settings.generation_concurrency,
          offer: settings.offer,
          prompt_template: settings.prompt_template,
          general_rules: settings.general_rules,
          channel_rules: settings.channel_rules,
          opt_out_line: settings.opt_out_line,
          default_models: settings.default_models,
          partnership_models: settings.partnership_models,
          humanize_enabled: settings.humanize_enabled,
          humanize_models: settings.humanize_models,
          signature: settings.signature,
          banned_phrases: parseBannedPhrases(banned),
          follow_up_intervals: settings.follow_up_intervals,
        }),
      });
      apply(saved);
      setMessage("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings");
    } finally {
      setBusy(false);
    }
  }

  const defaults = settings.defaults;

  function setSlotModel(provider: string, slot: string, model: string) {
    if (!settings) return;
    const current = settings.default_models?.[provider] ?? {};
    set("default_models", { ...settings.default_models, [provider]: { ...current, [slot]: model } });
  }

  return (
    <>
      <header className="settings-section-header">
        <h2>Partner outreach</h2>
        <p>Offer, prompt and generation settings for the Partner Agencies section. Email sending settings come later.</p>
      </header>
      {error ? <div className="error-banner">{error}</div> : null}
      {message ? <div className="notice-banner">{message}</div> : null}

      <section className="panel agency-section">
        <h2>Generation</h2>
        <div className="form-grid">
          <label className="form-field">
            Default agent
            <select className="input-control" value={settings.default_provider} onChange={(e) => set("default_provider", e.target.value)}>
              {Object.entries(PROVIDER_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <span className="field-hint">Uses the enabled configuration of that type in Settings → AI Agents. Can be changed per batch.</span>
          </label>
          <label className="form-field">
            Parallel agencies
            <input className="input-control" type="number" min={1} max={8} value={settings.generation_concurrency}
              onChange={(e) => set("generation_concurrency", Math.max(1, Math.min(8, Number(e.target.value) || 1)))} />
            <span className="field-hint">How many agencies are generated at the same time (1–8). Default 2.</span>
          </label>
          {(["follow_up_1", "follow_up_2"] as const).map((step) => (
            <label key={step} className="form-field">
              {step === "follow_up_1" ? "Follow-up 1 after (days)" : "Follow-up 2 after follow-up 1 (days)"}
              <input className="input-control" type="number" min={1} max={90} value={settings.follow_up_intervals[step] ?? defaults.follow_up_intervals[step]}
                onChange={(e) => set("follow_up_intervals", { ...settings.follow_up_intervals, [step]: Math.max(1, Math.min(90, Number(e.target.value) || 1)) })} />
              <span className="field-hint">
                When an email is marked as sent, the agency&apos;s next action date is set this many days later. Default {defaults.follow_up_intervals[step]}.
              </span>
            </label>
          ))}
          <label className="form-field">
            Restricted email countries
            <input className="input-control" value={restricted} onChange={(e) => setRestricted(e.target.value.toUpperCase())} />
            <span className="field-hint">ISO-2 codes. New agencies from these countries start with email outreach off.</span>
          </label>
        </div>
      </section>

      <section className="panel agency-section">
        <h2>Default models</h2>
        <p className="field-hint">
          Model for each message type. The Generate dialog can override it for one batch. Empty uses the model of the agent
          configuration in Settings → AI Agents; Claude Code never runs without a model.
        </p>
        <table className="model-table">
          <thead>
            <tr>
              <th>Message</th>
              {["claude_code", "cursor"].map((provider) => <th key={provider}>{PROVIDER_LABELS[provider]}</th>)}
            </tr>
          </thead>
          <tbody>
            {MODEL_SLOTS.map((slot) => (
              <tr key={slot}>
                <td>{MODEL_SLOT_LABELS[slot]}</td>
                {["claude_code", "cursor"].map((provider) => {
                  const info = providerModels?.find((item) => item.provider === provider);
                  const value = settings.default_models?.[provider]?.[slot] ?? "";
                  const ids = provider === "claude_code" ? CLAUDE_MODELS : (info?.models ?? []).map((model) => model.id);
                  // Keep a saved Cursor model visible even when the live list is unavailable.
                  const options = value && !ids.includes(value) ? [value, ...ids] : ids;
                  const fallback = info?.configuration_model;
                  return (
                    <td key={provider}>
                      <select
                        className="input-control"
                        aria-label={`${PROVIDER_LABELS[provider]} model for ${MODEL_SLOT_LABELS[slot]}`}
                        value={value}
                        onChange={(e) => setSlotModel(provider, slot, e.target.value)}
                      >
                        <option value="">{fallback ? `Agent config (${fallback})` : provider === "claude_code" ? "Not set" : "Agent default"}</option>
                        {options.map((id) => <option key={id} value={id}>{id}</option>)}
                      </select>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {providerModels?.find((item) => item.provider === "cursor")?.error ? (
          <p className="field-hint">Cursor model list unavailable: {providerModels.find((item) => item.provider === "cursor")?.error}</p>
        ) : null}
      </section>

      <section className="panel agency-section">
        <h2>Humanize and text rules</h2>
        <p className="field-hint">
          After a draft is generated, a second agent call rewrites it by the humanizer skill (github.com/blader/humanizer, MIT) so it reads like
          a person wrote it. Facts, names, numbers, the link and the opt-out line stay; if they change, the original draft is kept. Review drafts
          shows both versions. Then the text rules below are checked in code: quotes, ellipses and non-breaking spaces are fixed automatically;
          dashes, banned phrases, formal closings, emoji or markdown trigger one automatic regeneration, and what is left becomes a warning.
        </p>
        <label className="form-field toggle-field">
          <input type="checkbox" checked={settings.humanize_enabled} onChange={(e) => set("humanize_enabled", e.target.checked)} />
          Run the Humanize pass after generation
        </label>
        <div className="form-grid">
          <label className="form-field">
            Humanize model · Claude Code
            <select className="input-control" value={settings.humanize_models.claude_code || defaults.humanize_models.claude_code}
              onChange={(e) => set("humanize_models", { ...settings.humanize_models, claude_code: e.target.value })}>
              {CLAUDE_MODELS.map((id) => <option key={id} value={id}>{id}</option>)}
            </select>
            <span className="field-hint">Default sonnet.</span>
          </label>
          <label className="form-field">
            Humanize model · Cursor
            <select className="input-control" value={settings.humanize_models.cursor || ""}
              onChange={(e) => set("humanize_models", { ...settings.humanize_models, cursor: e.target.value })}>
              <option value="">Same as the generation model</option>
              {(() => {
                const ids = (providerModels?.find((item) => item.provider === "cursor")?.models ?? []).map((model) => model.id);
                const value = settings.humanize_models.cursor || "";
                return (value && !ids.includes(value) ? [value, ...ids] : ids).map((id) => <option key={id} value={id}>{id}</option>);
              })()}
            </select>
          </label>
          <label className="form-field">
            Signature
            <input className="input-control" placeholder={settings.offer.sender_name || "Sender name"} value={settings.signature}
              onChange={(e) => set("signature", e.target.value)} />
            <span className="field-hint">
              Added to emails on its own line (before the opt-out line). Empty uses the sender name
              {settings.offer.sender_name ? ` (${settings.offer.sender_name})` : ", which is empty now, so no signature is added"}.
            </span>
          </label>
        </div>
        <label className="form-field">
          <span className="prompt-label">
            Banned words and phrases (one per line)
            {parseBannedPhrases(banned).join("\n") !== defaults.banned_phrases.join("\n") ? (
              <button type="button" className="btn secondary btn-xs" onClick={(e) => { e.preventDefault(); setBanned(defaults.banned_phrases.join("\n")); }}>
                Reset to default
              </button>
            ) : <span className="cell-sub">default</span>}
          </span>
          <textarea className="input-control md-textarea" rows={10} value={banned} onChange={(e) => setBanned(e.target.value)} />
          <span className="field-hint">Case is ignored; a single word also matches its forms (leverage → leveraging). Sent to the agent and checked after generation.</span>
        </label>
      </section>

      <section className="panel agency-section">
        <h2>Our offer</h2>
        <div className="form-grid">
          {OFFER_FIELDS.map(([key, label, placeholder]) => (
            <label key={key} className="form-field">
              {label}
              {key === "services_summary" || key === "pricing" ? (
                <textarea className="input-control" rows={3} placeholder={placeholder} value={settings.offer[key] || ""}
                  onChange={(e) => set("offer", { ...settings.offer, [key]: e.target.value })} />
              ) : (
                <input className="input-control" placeholder={placeholder} value={settings.offer[key] || ""}
                  onChange={(e) => set("offer", { ...settings.offer, [key]: e.target.value })} />
              )}
            </label>
          ))}
        </div>
      </section>

      <section className="panel agency-section">
        <h2>Partnership models</h2>
        <p className="field-hint">
          Formats of working together. Enabled formats go into the prompt in this order; with Offer “Auto” the agent picks the lead format
          per agency. Percentages, durations and promises are taken only from the terms below.
        </p>
        {!/\{\{\s*partnership\s*\}\}/.test(settings.prompt_template) ? (
          <div className="notice-banner">
            Your prompt template has no {"{{partnership}}"} placeholder, so these formats are not sent to the agent. Add it to the template below.
          </div>
        ) : null}
        <PartnershipModelsEditor models={settings.partnership_models} onChange={(models) => set("partnership_models", models)} />
        <div>
          <button type="button" className="btn secondary btn-sm" onClick={() => set("partnership_models", settings.defaults.partnership_models)}>
            Reset to default formats
          </button>
        </div>
      </section>

      <section className="panel agency-section">
        <h2>Prompt</h2>
        <p className="field-hint">
          Placeholders: {"{{general_rules}} {{channel_rules}} {{offer}} {{offer_company}} {{partnership}} {{agency}} {{contact}} {{channel}} {{step}} {{previous_messages}} {{variants}}"}.
          The answer format (JSON with variants) is added automatically.
        </p>
        <PromptText label="Prompt template" value={settings.prompt_template} fallback={defaults.prompt_template} rows={18}
          onChange={(value) => set("prompt_template", value)} />
        <PromptText label="General rules" value={settings.general_rules} fallback={defaults.general_rules} rows={7}
          onChange={(value) => set("general_rules", value)} />
        <PromptText label="Opt-out line (added to initial emails when missing)" value={settings.opt_out_line} fallback={defaults.opt_out_line} rows={2}
          onChange={(value) => set("opt_out_line", value)} />
        {RULE_LABELS.map(([key, label]) => (
          <PromptText key={key} label={`Rules · ${label}`} value={settings.channel_rules[key] || ""} fallback={defaults.channel_rules[key] || ""} rows={7}
            onChange={(value) => set("channel_rules", { ...settings.channel_rules, [key]: value })} />
        ))}
      </section>

      <div className="form-actions">
        <button type="button" className="btn" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save settings"}</button>
      </div>
    </>
  );
}

function PromptText({ label, value, fallback, rows, onChange }: { label: string; value: string; fallback: string; rows: number; onChange: (value: string) => void }) {
  const changed = value.trim() !== fallback.trim();
  return (
    <label className="form-field">
      <span className="prompt-label">
        {label}
        {changed ? (
          <button type="button" className="btn secondary btn-xs" onClick={(e) => { e.preventDefault(); onChange(fallback); }}>
            Reset to default
          </button>
        ) : <span className="cell-sub">default</span>}
      </span>
      <textarea className="input-control md-textarea" rows={rows} value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}
