"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch, apiPath } from "@/lib/api";

type Company = { id: number; name: string; normalized_domain: string | null };
type Role = { value: string; label: string };
type Job = {
  id: number;
  status: string;
  progress_percent: number;
  progress_message: string | null;
  results_count: number;
  error_message: string | null;
};
type Result = {
  id: number;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  normalized_role: string | null;
  email: string | null;
  company_name: string | null;
  discovery_provider: string | null;
  discovery_method: string | null;
  source_url: string | null;
  email_status: string;
  verification_status: string | null;
  verification_provider: string | null;
  verified_at: string | null;
  priority_score: number | null;
  priority_explanation: string | null;
  import_status: string;
  audit_json: string | null;
  person_key: string | null;
  is_preferred_email: boolean;
  email_finder_called: boolean;
  discovery_outcome: string | null;
  methods_used: string | null;
  alternate_emails_json: string | null;
};

function parseMethods(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? v : [];
  } catch {
    return raw.split(",").map((s) => s.trim()).filter(Boolean);
  }
}

export default function EmailDiscoveryPage() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [selectedCompanies, setSelectedCompanies] = useState<Set<number>>(new Set());
  const [selectedRoles, setSelectedRoles] = useState<Set<string>>(new Set());
  const [usePublic, setUsePublic] = useState(true);
  const [useHunter, setUseHunter] = useState(true);
  const [useDomainSearch, setUseDomainSearch] = useState(false);
  const [verify, setVerify] = useState(true);
  const [forceRefresh, setForceRefresh] = useState(false);
  const [mockMode, setMockMode] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<Result | null>(null);
  const [filterRole, setFilterRole] = useState("");
  const [filterProvider, setFilterProvider] = useState("");
  const [actionBusy, setActionBusy] = useState<number | null>(null);

  useEffect(() => {
    apiFetch<{ items: Company[] }>("/api/v1/companies?page_size=100").then((r) => setCompanies(r.items));
    apiFetch<Role[]>("/api/v1/contact-discovery/roles").then((r) => {
      setRoles(r);
      setSelectedRoles(new Set(r.map((x) => x.value)));
    });
    apiFetch<{ mock?: boolean }>("/api/v1/contact-discovery/hunter/capabilities").then((c) =>
      setMockMode(Boolean(c.mock))
    );
  }, []);

  const refreshResults = useCallback(async (jobId: number, poll = false) => {
    const j = await apiFetch<Job>(`/api/v1/contact-discovery/jobs/${jobId}`);
    setJob(j);
    if (poll && (j.status === "running" || j.status === "queued")) {
      setTimeout(() => refreshResults(jobId, true), 2000);
      return;
    }
    let q = `/api/v1/contact-discovery/jobs/${jobId}/results?page_size=200`;
    if (filterRole) q += `&role=${encodeURIComponent(filterRole)}`;
    if (filterProvider) q += `&provider=${encodeURIComponent(filterProvider)}`;
    const res = await apiFetch<{ items: Result[] }>(q);
    setResults(res.items);
    setLoading(false);
    if (j.error_message) setError(j.error_message);
  }, [filterProvider, filterRole]);

  async function startJob() {
    if (selectedCompanies.size === 0) {
      setError("Select at least one company");
      return;
    }
    setError(null);
    setLoading(true);
    setResults([]);
    try {
      const created = await apiFetch<Job>("/api/v1/contact-discovery/jobs", {
        method: "POST",
        body: JSON.stringify({
          company_ids: Array.from(selectedCompanies),
          target_roles: Array.from(selectedRoles),
          providers: useHunter ? ["hunter"] : [],
          use_public_website: usePublic,
          use_hunter_domain_search: useDomainSearch,
          verify_emails: verify,
          force_refresh: forceRefresh,
          auto_start: true,
        }),
      });
      await refreshResults(created.id, true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start job");
      setLoading(false);
    }
  }

  async function importSelected() {
    if (!job || selected.size === 0) return;
    await apiFetch("/api/v1/contact-discovery/results/import", {
      method: "POST",
      body: JSON.stringify({ result_ids: Array.from(selected) }),
    });
    await refreshResults(job.id, false);
  }

  async function setPreferred(r: Result) {
    if (!job) return;
    setActionBusy(r.id);
    try {
      await apiFetch(`/api/v1/contact-discovery/results/${r.id}/preferred`, { method: "POST" });
      await refreshResults(job.id, false);
      if (detail?.id === r.id || detail?.person_key === r.person_key) {
        const res = await apiFetch<{ items: Result[] }>(
          `/api/v1/contact-discovery/jobs/${job.id}/results?page_size=200`
        );
        setDetail(res.items.find((x) => x.id === r.id) ?? null);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to set preferred email");
    } finally {
      setActionBusy(null);
    }
  }

  async function reEnrich(r: Result) {
    if (!job) return;
    setActionBusy(r.id);
    try {
      await apiFetch(`/api/v1/contact-discovery/results/${r.id}/re-enrich?force_refresh=true`, {
        method: "POST",
      });
      await refreshResults(job.id, false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-enrichment failed");
    } finally {
      setActionBusy(null);
    }
  }

  function toggleCompany(id: number) {
    setSelectedCompanies((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  const groupedPreferred = new Map<string, Result[]>();
  for (const r of results) {
    const key = r.person_key || `row:${r.id}`;
    const list = groupedPreferred.get(key) ?? [];
    list.push(r);
    groupedPreferred.set(key, list);
  }

  return (
    <>
      <h1 className="page-title">Email Discovery</h1>
      <p style={{ color: "var(--muted)", marginTop: "-0.5rem" }}>
        Public website discovery → Hunter Email Finder (when name + domain known) → optional verification. Scores are
        heuristic, not a guarantee of lead quality. Configure{" "}
        <Link href="/settings" style={{ color: "var(--accent)" }}>
          Hunter
        </Link>{" "}
        or use <code>POMLEAD_MOCK_PROVIDERS=1</code> for labeled mock data.
      </p>
      {mockMode && (
        <div className="panel" style={{ borderColor: "var(--accent)" }}>
          Mock provider mode is active — results are labeled in audit data and are not live Hunter data.
        </div>
      )}
      {error && <div className="error-banner">{error}</div>}

      <div className="panel">
        <h3>Companies</h3>
        <div style={{ maxHeight: 180, overflow: "auto" }}>
          {companies.map((c) => (
            <label key={c.id} style={{ display: "block", marginBottom: 4 }}>
              <input type="checkbox" checked={selectedCompanies.has(c.id)} onChange={() => toggleCompany(c.id)} />{" "}
              {c.name} {c.normalized_domain ? `(${c.normalized_domain})` : ""}
            </label>
          ))}
        </div>
        <h3 style={{ marginTop: "1rem" }}>Target roles</h3>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          {roles.map((r) => (
            <label key={r.value}>
              <input
                type="checkbox"
                checked={selectedRoles.has(r.value)}
                onChange={(e) => {
                  const n = new Set(selectedRoles);
                  if (e.target.checked) n.add(r.value);
                  else n.delete(r.value);
                  setSelectedRoles(n);
                }}
              />{" "}
              {r.label}
            </label>
          ))}
        </div>
        <div className="toolbar" style={{ marginTop: "1rem", flexWrap: "wrap" }}>
          <label>
            <input type="checkbox" checked={useHunter} onChange={(e) => setUseHunter(e.target.checked)} /> Hunter Email
            Finder
          </label>
          <label>
            <input type="checkbox" checked={usePublic} onChange={(e) => setUsePublic(e.target.checked)} /> Public website
          </label>
          <label title="Uses extra Hunter credits — off by default">
            <input
              type="checkbox"
              checked={useDomainSearch}
              onChange={(e) => setUseDomainSearch(e.target.checked)}
            />{" "}
            Hunter domain search (optional)
          </label>
          <label>
            <input type="checkbox" checked={verify} onChange={(e) => setVerify(e.target.checked)} /> Verify emails
          </label>
          <label title="Bypass provider reuse cache for this job">
            <input type="checkbox" checked={forceRefresh} onChange={(e) => setForceRefresh(e.target.checked)} /> Force
            refresh (ignore cache)
          </label>
          <button type="button" className="btn" disabled={loading} onClick={startJob}>
            {loading ? "Running…" : "Start enrichment"}
          </button>
        </div>
      </div>

      {job && (
        <div className="panel">
          Job #{job.id} — {job.status} — {job.progress_percent}% — {job.results_count} contacts
          {job.progress_message && <div style={{ color: "var(--muted)" }}>{job.progress_message}</div>}
        </div>
      )}

      {results.length > 0 && (
        <div className="panel">
          <div className="toolbar">
            <select value={filterRole} onChange={(e) => setFilterRole(e.target.value)}>
              <option value="">All roles</option>
              {roles.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
            <select value={filterProvider} onChange={(e) => setFilterProvider(e.target.value)}>
              <option value="">All providers</option>
              <option value="hunter">Hunter</option>
              <option value="public_website">Public website</option>
            </select>
            <button type="button" className="btn secondary" onClick={() => job && refreshResults(job.id)}>
              Apply filters
            </button>
            <button type="button" className="btn secondary" onClick={importSelected} disabled={selected.size === 0}>
              Import to CRM
            </button>
            {job && (
              <a className="btn secondary" href={apiPath(`/api/v1/contact-discovery/jobs/${job.id}/export/csv`)}>
                Export CSV
              </a>
            )}
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th></th>
                <th>Name</th>
                <th>Title</th>
                <th>Email</th>
                <th>Preferred</th>
                <th>Methods</th>
                <th>Finder</th>
                <th>Outcome</th>
                <th>Verify</th>
                <th>Score</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => {
                const methods = parseMethods(r.methods_used);
                const busy = actionBusy === r.id;
                return (
                  <tr key={r.id} style={!r.is_preferred_email ? { opacity: 0.85 } : undefined}>
                    <td>
                      <input
                        type="checkbox"
                        checked={selected.has(r.id)}
                        onChange={() => {
                          const n = new Set(selected);
                          if (n.has(r.id)) n.delete(r.id);
                          else n.add(r.id);
                          setSelected(n);
                        }}
                      />
                    </td>
                    <td>{[r.first_name, r.last_name].filter(Boolean).join(" ") || "—"}</td>
                    <td>{r.job_title || r.normalized_role || "—"}</td>
                    <td>
                      {r.email || "—"}
                      {r.is_preferred_email && r.email ? (
                        <span style={{ marginLeft: 6, fontSize: "0.75rem", color: "var(--accent)" }}>★</span>
                      ) : null}
                    </td>
                    <td>
                      {r.is_preferred_email ? (
                        "Yes"
                      ) : (
                        <button
                          type="button"
                          className="btn secondary"
                          disabled={busy || !r.email}
                          onClick={() => setPreferred(r)}
                        >
                          Set preferred
                        </button>
                      )}
                    </td>
                    <td title={methods.join(", ") || r.discovery_method || ""}>
                      {methods.length ? methods.join(", ") : r.discovery_method || r.discovery_provider || "—"}
                    </td>
                    <td>{r.email_finder_called ? "Called" : "—"}</td>
                    <td>{r.discovery_outcome || "—"}</td>
                    <td title={r.verified_at ? `${r.verification_provider || "provider"} @ ${r.verified_at}` : ""}>
                      {r.verification_status || r.email_status}
                      {r.verified_at ? (
                        <div style={{ fontSize: "0.7rem", color: "var(--muted)" }}>
                          {new Date(r.verified_at).toLocaleDateString()}
                        </div>
                      ) : null}
                    </td>
                    <td title={r.priority_explanation || ""}>{r.priority_score ?? "—"}</td>
                    <td>
                      <button type="button" className="btn secondary" onClick={() => setDetail(r)}>
                        Details
                      </button>
                      <button
                        type="button"
                        className="btn secondary"
                        style={{ marginLeft: 4 }}
                        disabled={busy || !r.first_name || !r.last_name}
                        onClick={() => reEnrich(r)}
                      >
                        Re-enrich
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {detail && (
        <div className="modal-backdrop" onClick={() => setDetail(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>
              {detail.first_name} {detail.last_name}
            </h3>
            <p style={{ fontSize: "0.9rem" }}>{detail.priority_explanation}</p>
            <p>
              <strong>Preferred:</strong> {detail.is_preferred_email ? "Yes" : "No — use Set preferred in table"}
            </p>
            <p>
              <strong>Email Finder:</strong> {detail.email_finder_called ? "Called" : "Not called"} — outcome:{" "}
              {detail.discovery_outcome || "—"}
            </p>
            <p>
              <strong>Methods:</strong> {parseMethods(detail.methods_used).join(", ") || "—"}
            </p>
            {detail.alternate_emails_json && (
              <p>
                <strong>Alternate emails:</strong> {detail.alternate_emails_json}
              </p>
            )}
            <p>
              Source:{" "}
              {detail.source_url ? (
                <a href={detail.source_url} target="_blank" rel="noreferrer">
                  {detail.source_url}
                </a>
              ) : (
                "—"
              )}
            </p>
            <pre style={{ fontSize: "0.8rem", whiteSpace: "pre-wrap" }}>{detail.audit_json}</pre>
            <div className="toolbar">
              {!detail.is_preferred_email && detail.email && (
                <button type="button" className="btn secondary" onClick={() => setPreferred(detail)}>
                  Set as preferred
                </button>
              )}
              <button
                type="button"
                className="btn secondary"
                disabled={!detail.first_name || !detail.last_name}
                onClick={() => reEnrich(detail)}
              >
                Re-enrich contact
              </button>
              <button type="button" className="btn secondary" onClick={() => setDetail(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
