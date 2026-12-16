"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { MessageCard } from "@/components/partner/MessageCard";
import { Banners, ConfirmDialog, Pager } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { toQuery } from "@/lib/crm-logic";
import { DraftPage, PARTNER_API, PartnerMeta } from "@/lib/partner";
import { CHANNEL_LABELS, PROVIDER_LABELS, STEP_LABELS } from "@/lib/partner-logic";

const STATUS_OPTIONS = [
  ["draft", "Drafts"],
  ["approved", "Approved"],
  ["failed", "Failed"],
  ["", "All statuses"],
];

export default function ReviewDraftsPage() {
  const [status, setStatus] = useState("draft");
  const [channel, setChannel] = useState("");
  const [step, setStep] = useState("");
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [modelOptions, setModelOptions] = useState<string[]>([]);
  const [meta, setMeta] = useState<PartnerMeta | null>(null);

  useEffect(() => {
    apiFetch<PartnerMeta>(`${PARTNER_API}/meta`).then(setMeta).catch(() => setMeta(null));
  }, []);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<DraftPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const query = toQuery({ status, channel, step, provider, model, q, page, page_size: 25 });
      setData(await apiFetch<DraftPage>(`${PARTNER_API}/messages?${query}${status === "" ? "&status=" : ""}`));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load drafts");
    } finally {
      setLoading(false);
    }
  }, [status, channel, step, provider, model, q, page]);

  useEffect(() => {
    apiFetch<string[]>(`${PARTNER_API}/messages/models`)
      .then(setModelOptions)
      .catch(() => undefined);
  }, [data]);

  useEffect(() => {
    load();
  }, [load]);

  function reset<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
      setSelected(new Set());
    };
  }

  const ids = data?.items.map((item) => item.id) || [];
  const allSelected = ids.length > 0 && ids.every((id) => selected.has(id));

  async function bulkApprove() {
    setBusy(true);
    try {
      const result = await apiFetch<{ approved: number; blocked: number[]; skipped: number }>(`${PARTNER_API}/messages/bulk/approve`, {
        method: "POST",
        body: JSON.stringify({ ids: [...selected] }),
      });
      setSuccess(`Approved ${result.approved}.`);
      setError(
        result.blocked.length
          ? `${result.blocked.length} not approved: fix their problems first (too long, no subject, empty).`
          : null,
      );
      setSelected(new Set(result.blocked));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk approve failed");
    } finally {
      setBusy(false);
    }
  }

  async function bulkDelete() {
    setBusy(true);
    try {
      const result = await apiFetch<{ deleted: number }>(`${PARTNER_API}/messages/bulk/delete`, {
        method: "POST",
        body: JSON.stringify({ ids: [...selected] }),
      });
      setSuccess(`Deleted ${result.deleted}.`);
      setSelected(new Set());
      setConfirmDelete(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk delete failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-wide">
      <p className="crumb"><Link href="/partner-agencies">← Partner Agencies</Link></p>
      <div className="page-header">
        <div>
          <h1 className="page-title">Review drafts</h1>
          <p className="page-subtitle">Edit, regenerate and approve generated messages. Nothing is sent without approval.</p>
        </div>
      </div>
      <Banners error={error} success={success} />
      <div className="toolbar">
        <input className="grow" placeholder="Search agency or text" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        <select value={status} onChange={(e) => reset(setStatus)(e.target.value)} aria-label="Status">
          {STATUS_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select value={channel} onChange={(e) => reset(setChannel)(e.target.value)} aria-label="Channel">
          <option value="">All channels</option>
          {Object.entries(CHANNEL_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select value={step} onChange={(e) => reset(setStep)(e.target.value)} aria-label="Step">
          <option value="">All steps</option>
          {Object.entries(STEP_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select value={provider} onChange={(e) => reset(setProvider)(e.target.value)} aria-label="Agent">
          <option value="">All agents</option>
          {Object.entries(PROVIDER_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select value={model} onChange={(e) => reset(setModel)(e.target.value)} aria-label="Model">
          <option value="">All models</option>
          {modelOptions.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
      </div>

      {data && data.items.length > 0 ? (
        <div className="bulk-bar panel">
          <label className="check-row">
            <input
              type="checkbox"
              checked={allSelected}
              onChange={() => setSelected(allSelected ? new Set() : new Set(ids))}
            />
            {selected.size ? `${selected.size} selected` : "Select page"}
          </label>
          <span className="bulk-sep" />
          <button type="button" className="btn btn-sm" disabled={!selected.size || busy} onClick={bulkApprove}>
            Approve selected
          </button>
          <button type="button" className="btn danger btn-sm" disabled={!selected.size || busy} onClick={() => setConfirmDelete(true)}>
            Delete selected
          </button>
        </div>
      ) : null}

      {loading && !data ? <p className="empty">Loading…</p> : null}
      {!loading && data && data.items.length === 0 ? (
        <p className="empty">Nothing here. Generate messages from the agencies table or an agency card.</p>
      ) : null}
      <div className="draft-list">
        {data?.items.map((draft) => (
          <div key={draft.id}>
            {!draft.email_outreach_allowed && draft.channel === "email" ? (
              <div className="field-hint danger-text">Email outreach is off for {draft.agency_name}; this email will not be sent.</div>
            ) : null}
            <MessageCard
              message={draft}
              agency={{ id: draft.agency_id, name: draft.agency_name }}
              partnershipModels={meta?.partnership_models}
              selectable
              selected={selected.has(draft.id)}
              onSelect={(on) =>
                setSelected((current) => {
                  const next = new Set(current);
                  if (on) next.add(draft.id);
                  else next.delete(draft.id);
                  return next;
                })
              }
              onChanged={load}
              onError={setError}
              onNotice={setSuccess}
            />
          </div>
        ))}
      </div>
      {data && data.total > data.page_size ? (
        <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={(p) => { setPage(p); setSelected(new Set()); }} />
      ) : null}
      {confirmDelete ? (
        <ConfirmDialog
          title="Delete messages"
          body={`Delete ${selected.size} selected ${selected.size === 1 ? "message" : "messages"}? Sent messages are always kept.`}
          confirmLabel="Delete"
          busy={busy}
          onConfirm={bulkDelete}
          onClose={() => setConfirmDelete(false)}
        />
      ) : null}
    </div>
  );
}
