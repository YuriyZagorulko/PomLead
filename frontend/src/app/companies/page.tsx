"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiFetch, apiPath } from "@/lib/api";

type Company = {
  id: number;
  name: string;
  website: string | null;
  normalized_domain: string | null;
  country: string | null;
  industry: string | null;
  lead_status: string;
  enrichment_status?: string;
  last_enrichment_at?: string | null;
};

type Paginated = {
  items: Company[];
  total: number;
  page: number;
  page_size: number;
};

const LEAD_STATUSES = [
  "new",
  "researching",
  "qualified",
  "contacted",
  "replied",
  "interested",
  "not_interested",
  "do_not_contact",
];

export default function CompaniesPage() {
  const [data, setData] = useState<Paginated | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [enrichmentFilter, setEnrichmentFilter] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    name: "",
    website: "",
    country: "",
    industry: "",
    lead_status: "new",
    notes: "",
  });

  const load = useCallback(async () => {
    setError(null);
    try {
      const q = new URLSearchParams({ page: String(page), page_size: "25" });
      if (search) q.set("search", search);
      if (enrichmentFilter) q.set("enrichment_status", enrichmentFilter);
      const res = await apiFetch<Paginated>(`/api/v1/companies?${q}`);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Load failed");
    }
  }, [page, search, enrichmentFilter]);

  useEffect(() => {
    load();
  }, [load]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/companies", {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          website: form.website || null,
          country: form.country || null,
          industry: form.industry || null,
          lead_status: form.lead_status,
          notes: form.notes || null,
        }),
      });
      setShowForm(false);
      setForm({ name: "", website: "", country: "", industry: "", lead_status: "new", notes: "" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    }
  }

  async function onEnrich(id: number) {
    try {
      const res = await apiFetch<{ decision_makers: number; enrichment_status: string }>(
        `/api/v1/companies/${id}/enrich`,
        { method: "POST" }
      );
      alert(`Enrichment: ${res.enrichment_status}, decision-makers: ${res.decision_makers}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enrichment failed");
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this company?")) return;
    try {
      await apiFetch(`/api/v1/companies/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  function exportCsv() {
    window.open(apiPath("/api/v1/companies/export/csv"), "_blank");
  }

  async function importCsv(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(apiPath("/api/v1/companies/import/csv"), { method: "POST", body: fd });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || "Import failed");
      alert(`Import complete: ${body.created} created, ${body.skipped} skipped`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  return (
    <>
      <h1 className="page-title">Companies</h1>
      {error && <div className="error-banner">{error}</div>}
      <div className="toolbar">
        <select
          value={enrichmentFilter}
          onChange={(e) => {
            setPage(1);
            setEnrichmentFilter(e.target.value);
          }}
        >
          <option value="">All enrichment</option>
          <option value="not_enriched">Not enriched</option>
          <option value="partially_enriched">Partially enriched</option>
          <option value="enriched">Enriched</option>
          <option value="no_public_contacts_found">No public contacts</option>
        </select>
        <input
          placeholder="Search..."
          value={search}
          onChange={(e) => {
            setPage(1);
            setSearch(e.target.value);
          }}
        />
        <button type="button" className="btn" onClick={() => setShowForm(true)}>
          Add company
        </button>
        <button type="button" className="btn secondary" onClick={exportCsv}>
          Export CSV
        </button>
        <label className="btn secondary" style={{ cursor: "pointer" }}>
          Import CSV
          <input
            type="file"
            accept=".csv"
            hidden
            onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])}
          />
        </label>
      </div>

      {!data ? (
        <p className="empty">Loading...</p>
      ) : data.items.length === 0 ? (
        <p className="empty">No companies yet. Add one or import a CSV.</p>
      ) : (
        <>
          <table className="data-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Domain</th>
                <th>Country</th>
                <th>Industry</th>
                <th>Enrichment</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>{c.normalized_domain || "—"}</td>
                  <td>{c.country || "—"}</td>
                  <td>{c.industry || "—"}</td>
                  <td>
                    <span className="badge">{c.enrichment_status || "not_enriched"}</span>
                  </td>
                  <td>
                    <span className="badge">{c.lead_status}</span>
                  </td>
                  <td>
                    <button type="button" className="btn secondary" onClick={() => onEnrich(c.id)}>
                      Enrich
                    </button>{" "}
                    <button type="button" className="btn danger" onClick={() => onDelete(c.id)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pagination">
            <button type="button" className="btn secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <span>
              Page {data.page} · {data.total} total
            </span>
            <button
              type="button"
              className="btn secondary"
              disabled={page * data.page_size >= data.total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </>
      )}

      {showForm && (
        <div className="modal-backdrop" onClick={() => setShowForm(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>New company</h3>
            <form onSubmit={onCreate}>
              <div className="form-grid">
                <div className="form-field">
                  <label>Name *</label>
                  <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Website</label>
                  <input value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Country</label>
                  <input value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Industry</label>
                  <input value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Lead status</label>
                  <select value={form.lead_status} onChange={(e) => setForm({ ...form, lead_status: e.target.value })}>
                    {LEAD_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="form-field" style={{ marginTop: "0.75rem" }}>
                <label>Notes</label>
                <textarea value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
              </div>
              <div className="toolbar" style={{ marginTop: "1rem" }}>
                <button type="submit" className="btn">
                  Save
                </button>
                <button type="button" className="btn secondary" onClick={() => setShowForm(false)}>
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
