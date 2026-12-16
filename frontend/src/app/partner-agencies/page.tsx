"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AgencyForm } from "@/components/partner/AgencyForm";
import { GenerateModal } from "@/components/partner/GenerateModal";
import { EmailStatusIcon, StageSelect } from "@/components/partner/StageBadge";
import { Banners, ConfirmDialog, Modal, Pager } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { downloadCsv, importCsv } from "@/lib/crm";
import { toQuery } from "@/lib/crm-logic";
import { AgencyListItem, AgencyPage, PARTNER_API, PartnerMeta } from "@/lib/partner";
import {
  PARTNERSHIP_UNKNOWN,
  PLATFORMS,
  PRIORITIES,
  STAGES,
  agencyPayload,
  emptyAgencyForm,
  formatDate,
  isDue,
  partnershipLabel,
} from "@/lib/partner-logic";

type Filters = {
  q: string;
  stage: string;
  country: string;
  platform: string;
  partnership: string;
  priority: string;
  action_due: boolean;
  email_blocked: boolean;
};

const EMPTY_FILTERS: Filters = { q: "", stage: "", country: "", platform: "", partnership: "", priority: "", action_due: false, email_blocked: false };

function filterParams(filters: Filters): string {
  return toQuery({
    q: filters.q,
    stage: filters.stage,
    country: filters.country.trim().toUpperCase(),
    platform: filters.platform,
    partnership: filters.partnership,
    priority: filters.priority,
    action_due: filters.action_due ? "true" : "",
    email_blocked: filters.email_blocked ? "true" : "",
  });
}

export default function PartnerAgenciesPage() {
  const [meta, setMeta] = useState<PartnerMeta | null>(null);
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [sort, setSort] = useState("created_at");
  const [direction, setDirection] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [data, setData] = useState<AgencyPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState(emptyAgencyForm());
  const [busy, setBusy] = useState(false);
  const [bulkStage, setBulkStage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [generateIds, setGenerateIds] = useState<number[] | null>(null);

  const query = useMemo(() => {
    const params = new URLSearchParams(filterParams(filters));
    params.set("sort", sort);
    params.set("direction", direction);
    return params;
  }, [filters, sort, direction]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams(query);
      params.set("page", String(page));
      params.set("page_size", String(pageSize));
      setData(await apiFetch<AgencyPage>(`${PARTNER_API}?${params.toString()}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load agencies");
    } finally {
      setLoading(false);
    }
  }, [query, page, pageSize]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    apiFetch<PartnerMeta>(`${PARTNER_API}/meta`).then(setMeta).catch(() => setMeta(null));
  }, []);

  function updateFilter<K extends keyof Filters>(key: K, value: Filters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  }

  function toggleSort(field: string) {
    if (sort === field) setDirection((current) => (current === "asc" ? "desc" : "asc"));
    else {
      setSort(field);
      setDirection("asc");
    }
    setPage(1);
  }

  function sortMark(field: string) {
    if (sort !== field) return null;
    return <span className="sort-icon">{direction === "asc" ? "▲" : "▼"}</span>;
  }

  const pageIds = data?.items.map((item) => item.id) || [];
  const allPageSelected = pageIds.length > 0 && pageIds.every((id) => selected.has(id));

  function togglePage() {
    setSelected((current) => {
      const next = new Set(current);
      if (allPageSelected) pageIds.forEach((id) => next.delete(id));
      else pageIds.forEach((id) => next.add(id));
      return next;
    });
  }

  function toggleOne(id: number) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function selectAllMatching() {
    try {
      const ids = await apiFetch<number[]>(`${PARTNER_API}/ids?${query.toString()}`);
      setSelected(new Set(ids));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not select agencies");
    }
  }

  async function onCreate() {
    const payload = agencyPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    setBusy(true);
    try {
      await apiFetch(PARTNER_API, { method: "POST", body: JSON.stringify(payload.body) });
      setFormOpen(false);
      setForm(emptyAgencyForm());
      setSuccess("Agency added.");
      setError(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add agency");
    } finally {
      setBusy(false);
    }
  }

  async function onInlineStage(item: AgencyListItem, stage: string) {
    try {
      await apiFetch(`${PARTNER_API}/${item.id}/stage`, { method: "POST", body: JSON.stringify({ stage }) });
      setData((current) =>
        current ? { ...current, items: current.items.map((row) => (row.id === item.id ? { ...row, stage } : row)) } : current,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change stage");
    }
  }

  async function onBulkStage() {
    if (!bulkStage || selected.size === 0) return;
    setBusy(true);
    try {
      const result = await apiFetch<{ changed: number }>(`${PARTNER_API}/bulk/stage`, {
        method: "POST",
        body: JSON.stringify({ ids: [...selected], stage: bulkStage }),
      });
      setSuccess(`Stage changed for ${result.changed} ${result.changed === 1 ? "agency" : "agencies"}.`);
      setBulkStage("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change stage");
    } finally {
      setBusy(false);
    }
  }

  async function onBulkDelete() {
    setBusy(true);
    try {
      const result = await apiFetch<{ deleted: number }>(`${PARTNER_API}/bulk/delete`, {
        method: "POST",
        body: JSON.stringify({ ids: [...selected] }),
      });
      setSuccess(`Deleted ${result.deleted} ${result.deleted === 1 ? "agency" : "agencies"} with their contacts, messages and activity.`);
      setSelected(new Set());
      setConfirmDelete(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete agencies");
    } finally {
      setBusy(false);
    }
  }

  function onExport(selectedOnly: boolean) {
    const params: Record<string, string> = selectedOnly ? {} : Object.fromEntries(query.entries());
    const search = new URLSearchParams(params);
    if (selectedOnly) [...selected].forEach((id) => search.append("id", String(id)));
    downloadCsv(`${PARTNER_API}/export/csv?${search.toString()}`, "partner-agencies.csv").catch((err: unknown) =>
      setError(err instanceof Error ? err.message : "Export failed"),
    );
  }

  async function onImport(file: File) {
    try {
      const result = await importCsv(`${PARTNER_API}/import/csv`, file);
      const { updated = 0 } = result as typeof result & { updated?: number };
      setSuccess(`Imported ${result.created} agencies, added ${updated} contacts, skipped ${result.skipped} rows.`);
      setError(result.errors[0] ? `Row ${result.errors[0].row}: ${result.errors[0].message}${result.errors.length > 1 ? ` (+${result.errors.length - 1} more)` : ""}` : null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <h1 className="page-title">Partner Agencies</h1>
          <p className="page-subtitle">Marketing and design agencies we offer white-label development to.</p>
        </div>
        <div className="row-actions">
          <button type="button" className="btn" onClick={() => { setForm(emptyAgencyForm()); setFormOpen(true); }}>
            Add agency
          </button>
          <Link className="btn secondary" href="/partner-agencies/drafts">
            Review drafts
          </Link>
          <button type="button" className="btn secondary" onClick={() => onExport(false)}>
            Export CSV
          </button>
          <label className="btn secondary file-btn" title="Columns: name, website, country, … contact_name, contact_role, contact_email. Repeat a website to add more contacts.">
            Import CSV
            <input
              type="file"
              accept=".csv,text/csv"
              hidden
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) onImport(file);
                event.target.value = "";
              }}
            />
          </label>
        </div>
      </div>
      <Banners error={error} success={success} />

      <div className="toolbar">
        <input className="grow" placeholder="Search name, website, contacts" value={filters.q} onChange={(e) => updateFilter("q", e.target.value)} />
        <select value={filters.stage} onChange={(e) => updateFilter("stage", e.target.value)} aria-label="Stage filter">
          <option value="">All stages</option>
          {STAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <input className="country-filter" placeholder="Country" maxLength={2} value={filters.country} onChange={(e) => updateFilter("country", e.target.value.toUpperCase())} />
        <select value={filters.platform} onChange={(e) => updateFilter("platform", e.target.value)} aria-label="Platform filter">
          <option value="">All platforms</option>
          {PLATFORMS.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
        <select value={filters.partnership} onChange={(e) => updateFilter("partnership", e.target.value)} aria-label="Partnership filter">
          <option value="">Any partnership</option>
          {(meta?.partnership_models ?? []).map((model) => <option key={model.key} value={model.key}>{model.name}</option>)}
          <option value={PARTNERSHIP_UNKNOWN}>Unknown</option>
          <option value="none">Not set</option>
        </select>
        <select value={filters.priority} onChange={(e) => updateFilter("priority", e.target.value)} aria-label="Priority filter">
          <option value="">All priorities</option>
          {PRIORITIES.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
        <label className="toggle-inline">
          <input type="checkbox" checked={filters.action_due} onChange={(e) => updateFilter("action_due", e.target.checked)} />
          Action due today
        </label>
        <label className="toggle-inline">
          <input type="checkbox" checked={filters.email_blocked} onChange={(e) => updateFilter("email_blocked", e.target.checked)} />
          Email blocked
        </label>
        {JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS) ? (
          <button type="button" className="btn secondary btn-sm" onClick={() => { setFilters(EMPTY_FILTERS); setPage(1); }}>
            Clear filters
          </button>
        ) : null}
      </div>

      {selected.size > 0 ? (
        <div className="bulk-bar panel">
          <strong>{selected.size} selected</strong>
          {data && selected.size < data.total ? (
            <button type="button" className="btn secondary btn-sm" onClick={selectAllMatching}>
              Select all {data.total} matching
            </button>
          ) : null}
          <button type="button" className="btn secondary btn-sm" onClick={() => setSelected(new Set())}>
            Clear selection
          </button>
          <span className="bulk-sep" />
          <button type="button" className="btn btn-sm" onClick={() => setGenerateIds([...selected])}>
            Generate messages
          </button>
          <select value={bulkStage} onChange={(e) => setBulkStage(e.target.value)} aria-label="New stage">
            <option value="">Change stage…</option>
            {STAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <button type="button" className="btn btn-sm" disabled={!bulkStage || busy} onClick={onBulkStage}>
            Apply
          </button>
          <button type="button" className="btn secondary btn-sm" onClick={() => onExport(true)}>
            Export CSV
          </button>
          <button type="button" className="btn danger btn-sm" onClick={() => setConfirmDelete(true)}>
            Delete
          </button>
        </div>
      ) : null}

      {loading && !data ? <p className="empty">Loading agencies…</p> : null}
      {!loading && data && data.items.length === 0 ? (
        <p className="empty">{data.total === 0 && JSON.stringify(filters) === JSON.stringify(EMPTY_FILTERS) ? "No agencies yet. Add one or import a CSV." : "No agencies match these filters."}</p>
      ) : null}
      {data && data.items.length > 0 ? (
        <div className="table-wrap panel">
          <table className="data-table partner-table">
            <thead>
              <tr>
                <th><input type="checkbox" aria-label="Select page" checked={allPageSelected} onChange={togglePage} /></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("name")}>Name {sortMark("name")}</button></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("country")}>Country {sortMark("country")}</button></th>
                <th>Platforms</th>
                <th>Partnership</th>
                <th>Primary contact</th>
                <th>Email</th>
                <th>LinkedIn</th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("stage")}>Stage {sortMark("stage")}</button></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("priority")}>Priority {sortMark("priority")}</button></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("last_contacted_at")}>Last contacted {sortMark("last_contacted_at")}</button></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("next_action_at")}>Next action {sortMark("next_action_at")}</button></th>
                <th>Messages</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => {
                const contact = item.primary_contact;
                return (
                  <tr key={item.id} className={selected.has(item.id) ? "row-selected" : ""}>
                    <td><input type="checkbox" aria-label={`Select ${item.name}`} checked={selected.has(item.id)} onChange={() => toggleOne(item.id)} /></td>
                    <td>
                      <Link href={`/partner-agencies/${item.id}`}>{item.name}</Link>
                      <div className="cell-sub">{item.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</div>
                    </td>
                    <td>
                      {item.country || "—"}
                      {!item.email_outreach_allowed ? <div className="cell-sub danger-text" title="Email outreach is off for this agency">no email</div> : null}
                    </td>
                    <td><div className="chip-row">{item.platforms.map((p) => <span key={p} className="chip">{p}</span>)}</div></td>
                    <td>
                      {item.partnership_interest.length ? (
                        <div className="chip-row">
                          {item.partnership_interest.map((key) => <span key={key} className="chip">{partnershipLabel(key, meta?.partnership_models)}</span>)}
                        </div>
                      ) : "—"}
                    </td>
                    <td>
                      {contact ? (
                        <>
                          {contact.full_name}
                          <div className="cell-sub">{contact.role}{item.contacts_count > 1 ? ` · +${item.contacts_count - 1}` : ""}</div>
                        </>
                      ) : "—"}
                    </td>
                    <td>
                      {contact?.email ? (
                        <span className="nowrap"><EmailStatusIcon status={contact.email_status} /> {contact.email}</span>
                      ) : "—"}
                    </td>
                    <td>
                      {contact?.linkedin_url ? (
                        <a href={contact.linkedin_url} target="_blank" rel="noopener noreferrer" className="icon-link" title="Open LinkedIn profile">in</a>
                      ) : "—"}
                    </td>
                    <td><StageSelect stage={item.stage} onChange={(stage) => onInlineStage(item, stage)} /></td>
                    <td>{item.priority || "—"}</td>
                    <td className="nowrap">{formatDate(item.last_contacted_at)}</td>
                    <td className={`nowrap${isDue(item.next_action_at) ? " due" : ""}`}>{formatDate(item.next_action_at)}</td>
                    <td className="nowrap" title="Drafts / sent">{item.drafts_count} / {item.sent_count}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <Pager
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            onPage={setPage}
            pageSizes={[25, 50, 100]}
            onPageSize={(size) => { setPageSize(size); setPage(1); }}
          />
        </div>
      ) : null}

      {formOpen ? (
        <Modal title="Add agency" onClose={() => setFormOpen(false)}>
          <AgencyForm form={form} onChange={setForm} meta={meta} onSubmit={onCreate} submitLabel="Add agency" busy={busy} />
        </Modal>
      ) : null}
      {generateIds ? (
        <GenerateModal agencyIds={generateIds} onClose={() => setGenerateIds(null)} onFinished={() => load()} />
      ) : null}
      {confirmDelete ? (
        <ConfirmDialog
          title="Delete agencies"
          body={`Delete ${selected.size} ${selected.size === 1 ? "agency" : "agencies"}? Their contacts, messages and activity are deleted too. This cannot be undone.`}
          confirmLabel="Delete"
          busy={busy}
          onConfirm={onBulkDelete}
          onClose={() => setConfirmDelete(false)}
        />
      ) : null}
    </div>
  );
}
