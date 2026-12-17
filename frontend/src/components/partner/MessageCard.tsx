"use client";

import Link from "next/link";
import { useState } from "react";
import { useJobPoll } from "@/components/partner/useJobPoll";
import { apiFetch } from "@/lib/api";
import { GenerationJob, OutreachMessage, PARTNER_API, jobFinished } from "@/lib/partner";
import {
  BLOCKING_WARNINGS,
  CHANNEL_LABELS,
  LINKEDIN_NOTE_LIMIT,
  PROVIDER_LABELS,
  STEP_LABELS,
  formatDate,
  markSentPayload,
  toDateTimeLocal,
  partnershipLabel,
  recipientLabel,
  warningLabel,
} from "@/lib/partner-logic";

type Props = {
  message: OutreachMessage;
  agency?: { id: number; name: string };
  selectable?: boolean;
  selected?: boolean;
  onSelect?: (on: boolean) => void;
  onChanged: () => void;
  onError: (message: string) => void;
  onNotice?: (message: string) => void;
  /** For readable format names; keys are shown without it. */
  partnershipModels?: { key: string; name: string }[];
};

const EDITABLE = ["draft", "approved"];
const LAST_FROM_KEY = "pomlead.partner.lastFromAddress";

export function MessageCard({ message, agency, selectable, selected, onSelect, onChanged, onError, onNotice, partnershipModels }: Props) {
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(message.subject || "");
  const [body, setBody] = useState(message.body);
  const [busy, setBusy] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const [marking, setMarking] = useState(false);
  const [sentAt, setSentAt] = useState("");
  const [fromAddress, setFromAddress] = useState("");
  const [regenJob, setRegenJob] = useState<GenerationJob | null>(null);
  const { job } = useJobPoll(regenJob, (finished) => {
    setRegenJob(null);
    if (finished.status === "failed" || finished.failed) {
      onError(`Regeneration failed: ${finished.items[0]?.errors.join("; ") || finished.error || "unknown error"}`);
    } else {
      onNotice?.("Draft regenerated.");
    }
    onChanged();
  });
  const regenerating = Boolean(job && !jobFinished(job));

  const editable = EDITABLE.includes(message.status);
  const humanized = message.original_body != null;
  const viewingOriginal = humanized && showOriginal && !editing;
  const blocking = message.warnings.some((warning) => BLOCKING_WARNINGS.includes(warning));
  const length = (editing ? body : message.body).length;

  async function act(action: () => Promise<unknown>, notice?: string) {
    setBusy(true);
    try {
      await action();
      if (notice) onNotice?.(notice);
      onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  function save() {
    act(async () => {
      await apiFetch(`${PARTNER_API}/messages/${message.id}`, {
        method: "PATCH",
        body: JSON.stringify({ subject: message.channel === "email" ? subject : null, body }),
      });
      setEditing(false);
    }, "Draft saved.");
  }

  function regenerate() {
    act(async () => {
      const created = await apiFetch<GenerationJob>(`${PARTNER_API}/messages/${message.id}/regenerate`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setRegenJob(created);
    });
  }

  function openMarkSent() {
    setSentAt(toDateTimeLocal(new Date()));
    setFromAddress(window.localStorage.getItem(LAST_FROM_KEY) || "");
    setMarking(true);
  }

  function markSent() {
    const payload = markSentPayload(message.channel, sentAt, fromAddress);
    if (!payload) {
      onError(message.channel === "email" ? "Enter the date and the address you sent it from." : "Enter the date.");
      return;
    }
    act(async () => {
      await apiFetch(`${PARTNER_API}/messages/${message.id}/mark-sent`, { method: "POST", body: JSON.stringify(payload) });
      if (payload.from_address) window.localStorage.setItem(LAST_FROM_KEY, payload.from_address);
      setMarking(false);
    }, "Marked as sent.");
  }

  async function copy() {
    const text = message.channel === "email" && message.subject ? `${message.subject}\n\n${message.body}` : message.body;
    try {
      await navigator.clipboard.writeText(text);
      onNotice?.("Copied.");
    } catch {
      onError("Clipboard is not available in this browser.");
    }
  }

  return (
    <article className={`message-card${blocking ? " message-blocked" : ""}${selected ? " row-selected" : ""}`}>
      <div className="message-head">
        {selectable ? (
          <input type="checkbox" aria-label="Select message" checked={Boolean(selected)} onChange={(e) => onSelect?.(e.target.checked)} />
        ) : null}
        <span className={`badge msg-${message.status}`}>{message.status.replace("_", " ")}</span>
        {agency ? <Link href={`/partner-agencies/${agency.id}`}><strong>{agency.name}</strong></Link> : null}
        <span className="cell-sub">
          {CHANNEL_LABELS[message.channel]} · {STEP_LABELS[message.sequence_step]}
          {message.variant_no > 1 ? ` · variant ${message.variant_no}` : ""}
          {message.contact_name ? ` · to ${message.contact_name}` : ""}
          {message.channel === "email"
            ? ` · ${recipientLabel({ address: message.recipient_email ?? null, general: Boolean(message.recipient_is_general) })}`
            : ""}
        </span>
        {message.agent_model ? (
          <span className="badge model-badge" title={`Generated by ${PROVIDER_LABELS[message.agent_provider || ""] || "agent"} with ${message.agent_model}`}>
            {message.agent_model}
          </span>
        ) : null}
        {message.offer_emphasis ? (
          <span className="badge offer-badge" title="Partnership format the message leads with">
            leads with {partnershipLabel(message.offer_emphasis, partnershipModels)}
          </span>
        ) : null}
        {humanized ? (
          <span className="badge model-badge" title={`Rewritten by the Humanize pass${message.humanize_model ? ` with ${message.humanize_model}` : ""}`}>
            humanized{message.humanize_model ? ` · ${message.humanize_model}` : ""}
          </span>
        ) : null}
        {message.low_personalization ? <span className="badge warn" title={message.personalization_note || ""}>low personalization</span> : null}
        <span className="activity-time">
          {message.agent_provider ? `${PROVIDER_LABELS[message.agent_provider] || message.agent_provider} · ` : ""}
          {message.generation_cost_usd ? `$${message.generation_cost_usd.toFixed(4)} · ` : ""}
          {message.status === "sent" && message.sender_mailbox ? `from ${message.sender_mailbox} · ` : ""}
          {formatDate(message.sent_at || message.updated_at || message.created_at, true)}
        </span>
      </div>

      {editing ? (
        <div className="stack">
          {message.channel === "email" ? (
            <input className="input-control" aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" />
          ) : null}
          <textarea className="input-control message-editor" rows={Math.min(16, Math.max(5, body.split("\n").length + 2))} value={body} onChange={(e) => setBody(e.target.value)} />
        </div>
      ) : (
        <>
          {humanized ? (
            <div className="version-switch" role="group" aria-label="Version">
              <button type="button" className={`btn btn-xs${viewingOriginal ? " secondary" : ""}`} aria-pressed={!viewingOriginal} onClick={() => setShowOriginal(false)}>
                After Humanize
              </button>
              <button type="button" className={`btn btn-xs${viewingOriginal ? "" : " secondary"}`} aria-pressed={viewingOriginal} onClick={() => setShowOriginal(true)}>
                Before (original)
              </button>
            </div>
          ) : null}
          {viewingOriginal ? (
            <>
              {message.original_subject ? <div className="message-subject">{message.original_subject}</div> : null}
              <div className="pre-wrap message-body message-original">{message.original_body}</div>
              <div className="field-hint">Original draft before the Humanize pass, for comparison only. Approve, Copy and Edit use the “After Humanize” text.</div>
            </>
          ) : (
            <>
              {message.subject ? <div className="message-subject">{message.subject}</div> : null}
              <div className="pre-wrap message-body">{message.body}</div>
            </>
          )}
        </>
      )}

      {message.channel === "linkedin_note" ? (
        <div className={`char-count${length > LINKEDIN_NOTE_LIMIT ? " danger-text" : ""}`}>
          {length} / {LINKEDIN_NOTE_LIMIT} characters
        </div>
      ) : null}
      {message.warnings.length ? (
        <ul className="warning-list">
          {message.warnings.map((warning) => (
            <li key={warning} className={BLOCKING_WARNINGS.includes(warning) ? "danger-text" : ""}>
              {warningLabel(warning)}
            </li>
          ))}
        </ul>
      ) : null}
      {message.personalization_note ? <div className="cell-sub">Agent: {message.personalization_note}</div> : null}
      {message.error ? <div className="field-error">{message.error}</div> : null}
      {regenerating ? <div className="field-hint">Regenerating… ({job?.status})</div> : null}
      {marking ? (
        <div className="mark-sent-form">
          <label className="form-field">
            Sent at
            <input className="input-control" type="datetime-local" value={sentAt} max={toDateTimeLocal(new Date())} onChange={(e) => setSentAt(e.target.value)} />
          </label>
          {message.channel === "email" ? (
            <label className="form-field">
              Sent from
              <input className="input-control" type="email" placeholder="you@yourdomain.com" value={fromAddress} onChange={(e) => setFromAddress(e.target.value)} />
            </label>
          ) : null}
          <span className="field-hint">
            Only records what you sent yourself; nothing is sent from PomLead. The agency moves to the next stage
            {message.channel === "email" && message.sequence_step !== "follow_up_2" ? " and the next follow-up date is set from the intervals in settings" : ""}.
          </span>
          <div className="row-actions">
            <button type="button" className="btn btn-xs" disabled={busy} onClick={markSent}>Save as sent</button>
            <button type="button" className="btn secondary btn-xs" onClick={() => setMarking(false)}>Cancel</button>
          </div>
        </div>
      ) : null}

      <div className="row-actions message-actions">
        {editing ? (
          <>
            <button type="button" className="btn btn-xs" disabled={busy} onClick={save}>Save</button>
            <button type="button" className="btn secondary btn-xs" onClick={() => { setEditing(false); setSubject(message.subject || ""); setBody(message.body); }}>Cancel</button>
          </>
        ) : (
          <>
            {message.status === "draft" ? (
              <button
                type="button"
                className="btn btn-xs"
                disabled={busy || blocking || regenerating}
                title={blocking ? "Fix the problems above first" : undefined}
                onClick={() => act(() => apiFetch(`${PARTNER_API}/messages/${message.id}/approve`, { method: "POST" }), "Approved.")}
              >
                Approve
              </button>
            ) : null}
            {message.status === "approved" ? (
              <button type="button" className="btn secondary btn-xs" disabled={busy} onClick={() => act(() => apiFetch(`${PARTNER_API}/messages/${message.id}/unapprove`, { method: "POST" }), "Moved back to draft.")}>
                Back to draft
              </button>
            ) : null}
            {editable ? (
              <button type="button" className="btn secondary btn-xs" disabled={busy || regenerating} onClick={() => { setSubject(message.subject || ""); setBody(message.body); setEditing(true); }}>
                Edit
              </button>
            ) : null}
            {editable || message.status === "failed" ? (
              <button type="button" className="btn secondary btn-xs" disabled={busy || regenerating} onClick={regenerate}>
                {regenerating ? "Regenerating…" : "Regenerate"}
              </button>
            ) : null}
            <button type="button" className="btn secondary btn-xs" onClick={copy}>Copy</button>
            {editable && !marking ? (
              <button type="button" className="btn secondary btn-xs" disabled={busy || regenerating} onClick={openMarkSent}>
                Mark as sent manually
              </button>
            ) : null}
            {!["sent", "sending"].includes(message.status) ? (
              <button type="button" className="btn secondary btn-xs danger-text" disabled={busy} onClick={() => act(() => apiFetch(`${PARTNER_API}/messages/${message.id}`, { method: "DELETE" }), "Deleted.")}>
                Delete
              </button>
            ) : null}
          </>
        )}
      </div>
    </article>
  );
}
