"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiFetch, apiPath } from "@/lib/api";

type Contact = {
  id: number;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  email_status: string;
  job_title: string | null;
  company_name: string | null;
  suppressed: boolean;
};

type Paginated = {
  items: Contact[];
  total: number;
  page: number;
  page_size: number;
};

const EMAIL_STATUSES = ["unknown", "public", "provider_discovered", "inferred", "verified", "invalid", "bounced", "suppressed"];

export default function ContactsPage() {
  const [data, setData] = useState<Paginated | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    email: "",
    job_title: "",
    email_status: "unknown",
    email_source: "",
  });

  const load = useCallback(async () => {
    setError(null);
    try {
      const q = new URLSearchParams({ page: String(page), page_size: "25" });
      if (search) q.set("search", search);
      const res = await apiFetch<Paginated>(`/api/v1/contacts?${q}`);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Load failed");
    }
  }, [page, search]);

  useEffect(() => {
    load();
  }, [load]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/contacts", {
        method: "POST",
        body: JSON.stringify({
          first_name: form.first_name || null,
          last_name: form.last_name || null,
          email: form.email || null,
          job_title: form.job_title || null,
          email_status: form.email_status,
          email_source: form.email_source || null,
        }),
      });
      setShowForm(false);
      setForm({ first_name: "", last_name: "", email: "", job_title: "", email_status: "unknown", email_source: "" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this contact?")) return;
    try {
      await apiFetch(`/api/v1/contacts/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  function exportCsv() {
    window.open(apiPath("/api/v1/contacts/export/csv"), "_blank");
  }

  async function importCsv(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(apiPath("/api/v1/contacts/import/csv"), { method: "POST", body: fd });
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
      <h1 className="page-title">Contacts</h1>
      {error && <div className="error-banner">{error}</div>}
      <div className="toolbar">
        <input
          placeholder="Search..."
          value={search}
          onChange={(e) => {
            setPage(1);
            setSearch(e.target.value);
          }}
        />
        <button type="button" className="btn" onClick={() => setShowForm(true)}>
          Add contact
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
        <p className="empty">No contacts yet.</p>
      ) : (
        <>
          <table className="data-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Status</th>
                <th>Title</th>
                <th>Company</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id}>
                  <td>
                    {[c.first_name, c.last_name].filter(Boolean).join(" ") || "—"}
                    {c.suppressed && <span className="badge" style={{ marginLeft: 6 }}>suppressed</span>}
                  </td>
                  <td>{c.email || "—"}</td>
                  <td>
                    <span className="badge">{c.email_status}</span>
                  </td>
                  <td>{c.job_title || "—"}</td>
                  <td>{c.company_name || "—"}</td>
                  <td>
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
            <h3 style={{ marginTop: 0 }}>New contact</h3>
            <form onSubmit={onCreate}>
              <div className="form-grid">
                <div className="form-field">
                  <label>First name</label>
                  <input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Last name</label>
                  <input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Email</label>
                  <input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Job title</label>
                  <input value={form.job_title} onChange={(e) => setForm({ ...form, job_title: e.target.value })} />
                </div>
                <div className="form-field">
                  <label>Email status</label>
                  <select
                    value={form.email_status}
                    onChange={(e) => setForm({ ...form, email_status: e.target.value })}
                  >
                    {EMAIL_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-field">
                  <label>Email source</label>
                  <input
                    value={form.email_source}
                    onChange={(e) => setForm({ ...form, email_source: e.target.value })}
                  />
                </div>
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
