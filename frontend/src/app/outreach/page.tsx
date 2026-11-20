"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { Banners } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";

type OutreachCompany = { id: number; name: string; description: string | null; people_count: number };

export default function OutreachPage() {
  const [rows, setRows] = useState<OutreachCompany[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await apiFetch<OutreachCompany[]>("/api/v1/crm/outreach/companies"));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load outreach companies");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      await apiFetch("/api/v1/crm/outreach/companies", {
        method: "POST",
        body: JSON.stringify({ name, description }),
      });
      setName("");
      setDescription("");
      setSuccess("Outreach company created.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the outreach company");
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <h1>LinkedIn Outreach</h1>
        <p>Each outreach company is a campaign workspace. It is separate from employer companies.</p>
      </header>
      <Banners error={error} success={success} />
      <form className="card form-grid" onSubmit={create}>
        <label>
          Name
          <input value={name} onChange={(event) => setName(event.target.value)} required />
        </label>
        <label>
          Description
          <textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} />
        </label>
        <button className="btn" type="submit">Create outreach company</button>
      </form>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr><th>Name</th><th>People</th><th>Description</th></tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td><Link href={`/outreach/${row.id}`}>{row.name}</Link></td>
                <td>{row.people_count}</td>
                <td>{row.description}</td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={3} className="empty">No outreach companies yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
