"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";

type Job = {
  id: number;
  name: string;
  status: string;
  progress_percent: number;
  progress_message: string | null;
  error_message: string | null;
  customers_found: number;
  agencies_found: number;
  case_studies_found: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

type Paginated = { items: Job[]; total: number; page: number; page_size: number };

export default function DiscoveryJobsPage() {
  const [data, setData] = useState<Paginated | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<Paginated>(`/api/v1/discovery/jobs?page=${page}`);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load jobs");
    }
  }, [page]);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  async function cancelJob(id: number) {
    await apiFetch(`/api/v1/discovery/jobs/${id}/cancel`, { method: "POST" });
    await load();
  }

  async function startJob(id: number) {
    await apiFetch(`/api/v1/discovery/jobs/${id}/start`, { method: "POST" });
    await load();
  }

  return (
    <>
      <h1 className="page-title">Discovery Jobs</h1>
      <div className="toolbar">
        <Link href="/lead-finder" className="btn">
          New discovery
        </Link>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {!data ? (
        <p className="empty">Loading…</p>
      ) : data.items.length === 0 ? (
        <p className="empty">No jobs yet. Start from Lead Finder.</p>
      ) : (
        <>
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Status</th>
                <th>Progress</th>
                <th>Customers</th>
                <th>Agencies</th>
                <th>Case studies</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((j) => (
                <tr key={j.id}>
                  <td>{j.id}</td>
                  <td>{j.name}</td>
                  <td>
                    <span className="badge">{j.status}</span>
                  </td>
                  <td>
                    {j.progress_percent}% {j.progress_message ? `— ${j.progress_message}` : ""}
                    {j.error_message && (
                      <div style={{ color: "var(--danger)", fontSize: "0.8rem" }}>{j.error_message}</div>
                    )}
                  </td>
                  <td>{j.customers_found}</td>
                  <td>{j.agencies_found}</td>
                  <td>{j.case_studies_found}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {(j.status === "pending" ||
                      (j.status === "queued" && !j.started_at && !j.finished_at)) && (
                      <button type="button" className="btn secondary" onClick={() => startJob(j.id)}>
                        {j.status === "queued" ? "Retry" : "Start"}
                      </button>
                    )}
                    {(j.status === "running" || j.status === "queued") && (
                      <button type="button" className="btn danger" onClick={() => cancelJob(j.id)}>
                        Cancel
                      </button>
                    )}
                    <Link href={`/lead-finder?job=${j.id}`} className="btn secondary" style={{ marginLeft: 6 }}>
                      Results
                    </Link>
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
              Page {data.page} · {data.total} jobs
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
    </>
  );
}
