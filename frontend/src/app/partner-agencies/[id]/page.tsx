"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityFeed } from "@/components/partner/ActivityFeed";
import { AgencyForm } from "@/components/partner/AgencyForm";
import { GenerateModal } from "@/components/partner/GenerateModal";
import { MessageCard } from "@/components/partner/MessageCard";
import { Markdown } from "@/components/partner/Markdown";
import { PartnershipPanel } from "@/components/partner/PartnershipPanel";
import { EmailStatusIcon, StageSelect } from "@/components/partner/StageBadge";
import { Banners, ConfirmDialog, Modal } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { AgencyDetail, OutreachMessage, PARTNER_API, PartnerMeta } from "@/lib/partner";
import {
  AgencyForm as AgencyFormState,
  CHANNEL_LABELS,
  EMAIL_STATUS_ICONS,
  STEP_LABELS,
  agencyPayload,
  formFromDetail,
  emailContact,
  emailRecipient,
  formatDate,
  isDue,
  recipientLabel,
} from "@/lib/partner-logic";

const CHANNEL_ORDER = ["email", "linkedin_note", "linkedin_dm"];
const STEP_ORDER = ["initial", "follow_up_1", "follow_up_2", "custom"];

function groupMessages(messages: OutreachMessage[]) {
  const groups: { channel: string; step: string; items: OutreachMessage[] }[] = [];
  for (const channel of CHANNEL_ORDER) {
    for (const step of STEP_ORDER) {
      const items = messages.filter((message) => message.channel === channel && message.sequence_step === step);
      if (items.length) groups.push({ channel, step, items });
    }
  }
  return groups;
}

export default function PartnerAgencyPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = Number(params.id);
  const [agency, setAgency] = useState<AgencyDetail | null>(null);
  const [meta, setMeta] = useState<PartnerMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<AgencyFormState | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [generateOpen, setGenerateOpen] = useState(false);
  const agencyIds = useMemo(() => [id], [id]);

  const load = useCallback(async () => {
    try {
      setAgency(await apiFetch<AgencyDetail>(`${PARTNER_API}/${id}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load agency");
    }
  }, [id]);

  useEffect(() => {
    load();
    apiFetch<PartnerMeta>(`${PARTNER_API}/meta`).then(setMeta).catch(() => setMeta(null));
  }, [load]);

  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setSuccess(message);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  function changeStage(stage: string) {
    run(() => apiFetch(`${PARTNER_API}/${id}/stage`, { method: "POST", body: JSON.stringify({ stage }) }), "Stage updated.");
  }

  function logEvent(type: "note" | "call_booked" | "call_done", text?: string) {
    const label = type === "note" ? "Note added." : type === "call_booked" ? "Call marked as booked." : "Call marked as done.";
    return run(() => apiFetch(`${PARTNER_API}/${id}/events`, { method: "POST", body: JSON.stringify({ type, text: text || null }) }), label);
  }

  async function onSave() {
    if (!form) return;
    const payload = agencyPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    setBusy(true);
    try {
      setAgency(await apiFetch<AgencyDetail>(`${PARTNER_API}/${id}`, { method: "PATCH", body: JSON.stringify(payload.body) }));
      setEditing(false);
      setSuccess("Agency saved.");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save agency");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete() {
    setBusy(true);
    try {
      await apiFetch(`${PARTNER_API}/${id}`, { method: "DELETE" });
      router.push("/partner-agencies");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete agency");
      setBusy(false);
    }
  }

  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      setSuccess(`${label} copied.`);
    } catch {
      setError("Clipboard is not available in this browser.");
    }
  }

  if (!agency) {
    return (
      <div className="page-wide">
        <p className="crumb"><Link href="/partner-agencies">← Partner Agencies</Link></p>
        <Banners error={error} success={null} />
        {!error ? <p className="empty">Loading agency…</p> : null}
      </div>
    );
  }

  const groups = groupMessages(agency.messages);
  const host = agency.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");

  return (
    <div className="page-wide">
      <p className="crumb"><Link href="/partner-agencies">← Partner Agencies</Link></p>
      <div className="page-header">
        <div>
          <h1 className="page-title">{agency.name}</h1>
          <p className="page-subtitle">
            <a href={agency.website} target="_blank" rel="noopener noreferrer">{host}</a>
            {agency.country ? ` · ${agency.country}` : ""}
            {agency.city ? ` · ${agency.city}` : ""}
            {agency.priority ? ` · Priority ${agency.priority}` : ""}
          </p>
        </div>
        <div className="row-actions">
          <StageSelect stage={agency.stage} onChange={changeStage} disabled={busy} />
          <button type="button" className="btn" onClick={() => setGenerateOpen(true)}>Generate messages</button>
          <button type="button" className="btn secondary" disabled={busy} onClick={() => logEvent("call_booked")}>Mark call booked</button>
          <button type="button" className="btn secondary" disabled={busy} onClick={() => logEvent("call_done")}>Mark call done</button>
          <button type="button" className="btn secondary" onClick={() => { setForm(formFromDetail(agency)); setEditing(true); }}>Edit</button>
          <button type="button" className="btn danger" onClick={() => setConfirmDelete(true)}>Delete</button>
        </div>
      </div>
      <Banners error={error} success={success} />
      {!agency.email_outreach_allowed ? <div className="notice-banner">Email outreach is off for this agency.</div> : null}

      <div className="agency-layout">
        <div className="agency-main">
          <section className="panel agency-section">
            <h2>Details</h2>
            <dl className="detail-grid">
              <dt>Platforms</dt><dd>{agency.platforms.length ? <div className="chip-row">{agency.platforms.map((p) => <span key={p} className="chip">{p}</span>)}</div> : "—"}</dd>
              <dt>Team size</dt><dd>{agency.size_range || "—"}</dd>
              <dt>Timezone</dt><dd>{agency.timezone || "—"}</dd>
              <dt>Source</dt><dd>{agency.source || "—"}</dd>
              <dt>Email goes to</dt><dd>{(() => {
                const contact = emailContact(agency.contacts);
                const recipient = emailRecipient(agency.general_email, contact);
                return `${recipientLabel(recipient)}${contact && recipient.address ? ` · greeting ${contact.full_name.split(" ")[0]}` : recipient.address ? " · “Hi there”" : ""}`;
              })()}</dd>
              <dt>General email</dt><dd>{agency.general_email ? <span className="nowrap">{agency.general_email} <button type="button" className="btn secondary btn-xs" onClick={() => copy(agency.general_email!, "Email")}>Copy</button></span> : "—"}</dd>
              <dt>Clutch</dt><dd>{agency.clutch_url ? <a href={agency.clutch_url} target="_blank" rel="noopener noreferrer">Open</a> : "—"}</dd>
              <dt>LinkedIn page</dt><dd>{agency.linkedin_company_url ? <a href={agency.linkedin_company_url} target="_blank" rel="noopener noreferrer">Open</a> : "—"}</dd>
              <dt>Last contacted</dt><dd>{formatDate(agency.last_contacted_at, true)}</dd>
              <dt>Next action</dt><dd className={isDue(agency.next_action_at) ? "due" : ""}>{formatDate(agency.next_action_at, true)}</dd>
              <dt>Tags</dt><dd>{agency.tags.length ? <div className="chip-row">{agency.tags.map((t) => <span key={t} className="chip">{t}</span>)}</div> : "—"}</dd>
            </dl>
            {agency.services ? (<><h3>Services</h3><p className="pre-wrap">{agency.services}</p></>) : null}
            {agency.fit_notes ? (<><h3>Why they fit</h3><p className="pre-wrap">{agency.fit_notes}</p></>) : null}
          </section>

          <section className="panel agency-section">
            <h2>Description</h2>
            {agency.description ? <Markdown text={agency.description} /> : <p className="empty">No description yet. Messages are generated from it, so add projects, clients and recent posts.</p>}
          </section>

          <PartnershipPanel
            agency={agency}
            meta={meta}
            onSaved={(saved) => {
              setAgency(saved);
              setError(null);
              setSuccess("Partnership details saved.");
            }}
            onError={setError}
          />

          <section className="panel agency-section">
            <h2>Contacts</h2>
            {agency.contacts.length === 0 ? <p className="empty">No contacts. Use Edit to add one.</p> : null}
            <ul className="contact-list">
              {agency.contacts.map((contact) => (
                <li key={contact.id} className="contact-card">
                  <div className="contact-head">
                    <strong>{contact.full_name}</strong>
                    <span className="cell-sub">{contact.role}</span>
                    {contact.is_primary ? <span className="badge ok">Primary</span> : null}
                    {contact.do_not_contact ? <span className="badge badge-danger">Do not contact</span> : null}
                  </div>
                  <div className="row-actions">
                    {contact.email ? (
                      <>
                        <span className="nowrap"><EmailStatusIcon status={contact.email_status} /> {contact.email}</span>
                        <span className="cell-sub">{EMAIL_STATUS_ICONS[contact.email_status]?.label}</span>
                        <button type="button" className="btn secondary btn-xs" onClick={() => copy(contact.email!, "Email")}>Copy email</button>
                      </>
                    ) : (
                      <span className="cell-sub">
                        {agency.general_email ? `No personal email: emails go to ${agency.general_email}` : "No email"}
                      </span>
                    )}
                    {contact.linkedin_url ? (
                      <a className="btn secondary btn-xs" href={contact.linkedin_url} target="_blank" rel="noopener noreferrer">Open LinkedIn</a>
                    ) : null}
                  </div>
                  {contact.notes ? <div className="cell-sub pre-wrap">{contact.notes}</div> : null}
                </li>
              ))}
            </ul>
          </section>

          <section className="panel agency-section">
            <h2>Messages</h2>
            {groups.length === 0 ? <p className="empty">No messages yet.</p> : null}
            {groups.map((group) => (
              <div key={`${group.channel}-${group.step}`} className="message-group">
                <h3>{CHANNEL_LABELS[group.channel]} · {STEP_LABELS[group.step]}</h3>
                {group.items.map((message) => (
                  <MessageCard
                    key={message.id}
                    message={message}
                    partnershipModels={meta?.partnership_models}
                    onChanged={load}
                    onError={setError}
                    onNotice={(text) => { setSuccess(text); setError(null); }}
                  />
                ))}
              </div>
            ))}
          </section>
        </div>

        <aside className="agency-side">
          <section className="panel agency-section">
            <h2>Activity</h2>
            <ActivityFeed activities={agency.activities} onAddNote={(text) => logEvent("note", text)} />
          </section>
        </aside>
      </div>

      {generateOpen ? (
        <GenerateModal agencyIds={agencyIds} onClose={() => setGenerateOpen(false)} onFinished={() => load()} />
      ) : null}
      {editing && form ? (
        <Modal title={`Edit ${agency.name}`} onClose={() => setEditing(false)}>
          <AgencyForm form={form} onChange={setForm} meta={meta} onSubmit={onSave} submitLabel="Save" busy={busy} />
        </Modal>
      ) : null}
      {confirmDelete ? (
        <ConfirmDialog
          title="Delete agency"
          body={`Delete ${agency.name}? Its contacts, messages and activity are deleted too. This cannot be undone.`}
          confirmLabel="Delete agency"
          busy={busy}
          onConfirm={onDelete}
          onClose={() => setConfirmDelete(false)}
        />
      ) : null}
    </div>
  );
}
