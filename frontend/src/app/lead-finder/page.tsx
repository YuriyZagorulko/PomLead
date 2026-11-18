"use client";

import { FormEvent, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";

type Source = { type: string; label: string; availability?: string };
type Country = { id: string; label: string; brave_country_code: string | null };

type LeadSearchConfig = {
  search_query: string;
  target_countries: string[];
  source_types: string[];
  max_agencies: number;
  max_pages: number;
  industry: string | null;
  min_case_study_age_days: number | null;
  seed_urls: string[];
  seed_mode: "web_and_manual" | "manual_only" | "brave_and_manual";
};

type LeadSearchProfile = {
  id: number;
  name: string;
  description: string;
  config: LeadSearchConfig;
  jobs_count: number;
  updated_at: string;
};

type QueryPlan = {
  queries: { text: string; country_label?: string; brave_country_code?: string }[];
  planner: string;
  exclusions: string[];
  notes: string[];
};

type DiscoveryResult = {
  id: number;
  customer_name: string;
  customer_domain: string | null;
  agency_name: string | null;
  discovered_via: string | null;
  case_study_url: string | null;
  project_description: string | null;
  source_excerpt: string | null;
  evidence_type?: string | null;
  evidence_text?: string | null;
  qualification_status?: string | null;
  importable_as_target_company?: boolean;
  discovered_at: string;
  crm_status: string;
  import_status: string;
};

type JobDetail = {
  id: number;
  status: string;
  name: string;
  progress_percent: number;
  progress_message: string | null;
  error_message: string | null;
  agencies_found: number;
  case_studies_found: number;
  customers_found: number;
  raw_candidates_found?: number;
  qualified_customers_found?: number;
  companies_found: number;
  brave_queries_executed: number;
  brave_unique_domains: number;
  lead_search_profile_name: string | null;
  config: Record<string, unknown>;
};

const DEFAULT_CONFIG: LeadSearchConfig = {
  search_query: "",
  target_countries: [],
  source_types: ["agency_case_study", "search_engine"],
  max_agencies: 10,
  max_pages: 30,
  industry: null,
  min_case_study_age_days: null,
  seed_urls: [],
  seed_mode: "web_and_manual",
};

type View = "list" | "edit" | "run";

function LeadFinderInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const profileParam = searchParams.get("profile");
  const jobParam = searchParams.get("job");

  const [view, setView] = useState<View>("list");
  const [profiles, setProfiles] = useState<LeadSearchProfile[]>([]);
  const [countries, setCountries] = useState<Country[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [editId, setEditId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [config, setConfig] = useState<LeadSearchConfig>(DEFAULT_CONFIG);
  const [seedUrlsText, setSeedUrlsText] = useState("");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [queryPlan, setQueryPlan] = useState<QueryPlan | null>(null);
  const [queriesExpanded, setQueriesExpanded] = useState(false);
  const [profileJobs, setProfileJobs] = useState<JobDetail[]>([]);
  const [activeProfile, setActiveProfile] = useState<LeadSearchProfile | null>(null);

  const [results, setResults] = useState<DiscoveryResult[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [evidence, setEvidence] = useState<DiscoveryResult | null>(null);

  const loadProfiles = useCallback(async () => {
    const list = await apiFetch<LeadSearchProfile[]>("/api/v1/lead-searches");
    setProfiles(list);
  }, []);

  useEffect(() => {
    if (!message) return;
    const t = window.setTimeout(() => setMessage(null), 8000);
    return () => window.clearTimeout(t);
  }, [message]);

  useEffect(() => {
    loadProfiles().catch(() => setProfiles([]));
    apiFetch<Country[]>("/api/v1/lead-searches/countries")
      .then(setCountries)
      .catch(() => setCountries([]));
    apiFetch<Source[]>("/api/v1/discovery/sources")
      .then(setSources)
      .catch(() => setSources([]));
  }, [loadProfiles]);

  useEffect(() => {
    if (jobParam) return;
    if (!profileParam) return;
    const pid = Number(profileParam);
    if (!Number.isFinite(pid) || pid <= 0) return;
    if (editId === pid && view === "edit") return;
    void loadProfileEditor(pid);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only react to profile deep-link
  }, [profileParam, jobParam]);

  const resetEditor = () => {
    setEditId(null);
    setName("");
    setDescription("");
    setConfig(DEFAULT_CONFIG);
    setSeedUrlsText("");
    setQueryPlan(null);
    setQueriesExpanded(false);
    setProfileJobs([]);
    setActiveProfile(null);
    setMessage(null);
    setLastSavedAt(null);
  };

  const openCreate = () => {
    resetEditor();
    setError(null);
    setView("edit");
    router.replace("/lead-finder", { scroll: false });
  };

  const loadProfileEditor = async (id: number, opts?: { showSpinner?: boolean }) => {
    if (opts?.showSpinner !== false) setLoading(true);
    try {
      const p = await apiFetch<LeadSearchProfile>(`/api/v1/lead-searches/${id}`);
      setEditId(p.id);
      setName(p.name);
      setDescription(p.description);
      setConfig({ ...DEFAULT_CONFIG, ...p.config });
      setSeedUrlsText((p.config.seed_urls || []).join("\n"));
      setActiveProfile(p);
      setLastSavedAt(p.updated_at);
      const jobs = await apiFetch<{ items: JobDetail[] }>(`/api/v1/lead-searches/${id}/jobs`);
      setProfileJobs(jobs.items);
      setView("edit");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load search");
    } finally {
      if (opts?.showSpinner !== false) setLoading(false);
    }
  };

  const openEdit = async (id: number) => {
    setError(null);
    setMessage(null);
    await loadProfileEditor(id);
    router.replace(`/lead-finder?profile=${id}`, { scroll: false });
  };

  const configPayload = useMemo(
    () => ({
      ...config,
      seed_urls: seedUrlsText
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      industry: config.industry || null,
    }),
    [config, seedUrlsText]
  );

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setLoading(true);
    try {
      const body = { name: name.trim(), description, config: configPayload };
      const wasCreate = !editId;
      let saved: LeadSearchProfile;
      if (editId) {
        saved = await apiFetch<LeadSearchProfile>(`/api/v1/lead-searches/${editId}`, {
          method: "PUT",
          body: JSON.stringify(body),
        });
      } else {
        saved = await apiFetch<LeadSearchProfile>("/api/v1/lead-searches", {
          method: "POST",
          body: JSON.stringify(body),
        });
      }
      setEditId(saved.id);
      setActiveProfile(saved);
      setLastSavedAt(saved.updated_at);
      await loadProfiles();
      const jobs = await apiFetch<{ items: JobDetail[] }>(`/api/v1/lead-searches/${saved.id}/jobs`);
      setProfileJobs(jobs.items);
      router.replace(`/lead-finder?profile=${saved.id}`, { scroll: false });
      setMessage(
        wasCreate
          ? `Search “${saved.name}” created and saved. You can run discovery or return to the list.`
          : `Changes saved for “${saved.name}”.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setLoading(false);
    }
  }

  async function previewQueries() {
    setError(null);
    try {
      const plan = await apiFetch<QueryPlan>(
        editId ? `/api/v1/lead-searches/${editId}/plan-queries` : "/api/v1/lead-searches/plan-queries",
        editId
          ? { method: "POST" }
          : {
              method: "POST",
              body: JSON.stringify({ description, config: configPayload }),
            }
      );
      setQueryPlan(plan);
      setQueriesExpanded(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query planning failed");
    }
  }

  async function runSearch(profileId: number) {
    setError(null);
    setLoading(true);
    setResults([]);
    setSelected(new Set());
    try {
      const created = await apiFetch<JobDetail>(`/api/v1/lead-searches/${profileId}/run`, {
        method: "POST",
        body: JSON.stringify({ auto_start: true }),
      });
      setView("run");
      setActiveProfile(profiles.find((p) => p.id === profileId) || null);
      router.replace(`/lead-finder?profile=${profileId}&job=${created.id}`);
      await loadJobResults(created.id, true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Run failed");
    } finally {
      setLoading(false);
    }
  }

  const loadJobResults = useCallback(async (jobId: number, pollWhileActive = false) => {
    try {
      const j = await apiFetch<JobDetail>(`/api/v1/discovery/jobs/${jobId}`);
      setJob(j);
      const cfg = j.config as { generated_queries?: unknown[]; query_plan?: QueryPlan };
      if (cfg.query_plan) setQueryPlan(cfg.query_plan);
      else if (cfg.generated_queries) {
        setQueryPlan({ queries: cfg.generated_queries as QueryPlan["queries"], planner: "saved", exclusions: [], notes: [] });
      }
      if (pollWhileActive && (j.status === "running" || j.status === "queued")) {
        setTimeout(() => loadJobResults(jobId, true), 2000);
        return;
      }
      const res = await apiFetch<{ items: DiscoveryResult[] }>(
        `/api/v1/discovery/jobs/${jobId}/results?page_size=200`
      );
      setResults(res.items);
      if (j.status === "failed" && j.error_message) setError(j.error_message);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load job");
      setJob(null);
      setResults([]);
    }
  }, []);

  useEffect(() => {
    if (!jobParam) return;
    const jobId = Number(jobParam);
    if (!Number.isFinite(jobId) || jobId <= 0) return;
    setView("run");
    if (profileParam) {
      const pid = Number(profileParam);
      if (Number.isFinite(pid)) {
        apiFetch<LeadSearchProfile>(`/api/v1/lead-searches/${pid}`)
          .then(setActiveProfile)
          .catch(() => setActiveProfile(null));
      }
    }
    loadJobResults(jobId, true);
  }, [jobParam, profileParam, loadJobResults]);

  async function duplicateProfile(id: number) {
    await apiFetch(`/api/v1/lead-searches/${id}/duplicate`, { method: "POST" });
    await loadProfiles();
  }

  async function deleteProfile(id: number, profileName: string) {
    if (!window.confirm(`Delete saved search “${profileName}”? Discovery job history is kept but unlinked.`)) return;
    await apiFetch(`/api/v1/lead-searches/${id}`, { method: "DELETE" });
    await loadProfiles();
    if (editId === id) {
      resetEditor();
      setView("list");
    }
  }

  function toggleCountry(id: string) {
    setConfig((c) => {
      const has = c.target_countries.includes(id);
      return {
        ...c,
        target_countries: has ? c.target_countries.filter((x) => x !== id) : [...c.target_countries, id],
      };
    });
  }

  function toggleSource(type: string) {
    setConfig((c) => {
      const has = c.source_types.includes(type);
      return {
        ...c,
        source_types: has ? c.source_types.filter((t) => t !== type) : [...c.source_types, type],
      };
    });
  }

  async function importSelected() {
    if (selected.size === 0 || !job) return;
    try {
      const res = await apiFetch<{
        imported: number;
        linked_existing: number;
        rejected: number;
        company_ids: number[];
      }>("/api/v1/discovery/results/import", {
        method: "POST",
        body: JSON.stringify({ result_ids: Array.from(selected) }),
      });
      const msg = [
        `Added ${res.imported} new company/companies to CRM.`,
        res.linked_existing ? `Linked ${res.linked_existing} existing.` : "",
        res.rejected ? `${res.rejected} row(s) skipped (not qualified end-customers).` : "",
      ]
        .filter(Boolean)
        .join(" ");
      if (res.company_ids.length > 0) {
        const enrich = window.confirm(
          `${msg}\n\nRun people discovery & contact enrichment for these ${res.company_ids.length} target companies now?`
        );
        if (enrich) {
          await apiFetch("/api/v1/companies/enrich-batch", {
            method: "POST",
            body: JSON.stringify({ company_ids: res.company_ids, use_hunter: true, verify_emails: true }),
          });
          alert("Enrichment started for imported companies. Check Companies for status.");
        } else {
          alert(msg);
        }
      } else {
        alert(msg || "Nothing imported.");
      }
      await loadJobResults(job.id, false);
      setSelected(new Set());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  const importableSelectedCount = useMemo(
    () =>
      results.filter((r) => selected.has(r.id) && r.importable_as_target_company !== false).length,
    [results, selected]
  );

  return (
    <>
      {error && <div className="error-banner">{error}</div>}
      {message && <div className="notice-banner">{message}</div>}

      {view === "list" && (
        <div className="panel">
          <div className="toolbar">
            <h3 style={{ margin: 0 }}>Saved searches</h3>
            <button type="button" className="btn" onClick={openCreate}>
              Create new search
            </button>
          </div>
          {profiles.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              No saved searches yet. Create one to describe agencies in natural language and run discovery campaigns.
            </p>
          ) : (
            <div className="card-grid">
              {profiles.map((p) => (
                <div key={p.id} className="card" style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  <strong>{p.name}</strong>
                  <p style={{ color: "var(--muted)", fontSize: "0.9rem", margin: 0 }}>
                    {p.description.slice(0, 120) || "No description"}
                    {p.description.length > 120 ? "…" : ""}
                  </p>
                  <div style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                    {p.jobs_count} job{p.jobs_count === 1 ? "" : "s"} · Updated{" "}
                    {new Date(p.updated_at).toLocaleString()}
                  </div>
                  <div className="toolbar" style={{ marginTop: "auto" }}>
                    <button type="button" className="btn secondary" onClick={() => openEdit(p.id)}>
                      Edit
                    </button>
                    <button type="button" className="btn" onClick={() => runSearch(p.id)} disabled={loading}>
                      Run
                    </button>
                    <button type="button" className="btn secondary" onClick={() => duplicateProfile(p.id)}>
                      Duplicate
                    </button>
                    <button type="button" className="btn secondary" onClick={() => deleteProfile(p.id, p.name)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {view === "edit" && (
        <div className="panel">
          <div className="toolbar">
            <button
              type="button"
              className="btn secondary"
              onClick={() => {
                setView("list");
                resetEditor();
                router.replace("/lead-finder", { scroll: false });
              }}
            >
              ← Back to searches
            </button>
            {editId && (
              <button type="button" className="btn" onClick={() => runSearch(editId)} disabled={loading}>
                Run search
              </button>
            )}
            {editId && (
              <span style={{ color: "var(--muted)", fontSize: "0.9rem", marginLeft: "auto" }}>
                {lastSavedAt
                  ? `Saved ${new Date(lastSavedAt).toLocaleString()}`
                  : activeProfile
                    ? `Saved ${new Date(activeProfile.updated_at).toLocaleString()}`
                    : null}
              </span>
            )}
          </div>
          {editId && !message && (
            <p style={{ color: "var(--muted)", fontSize: "0.9rem", marginTop: 0 }}>
              This search is saved. Use <strong>Run search</strong> to start discovery, or <strong>Back to searches</strong> to
              see all campaigns.
            </p>
          )}
          <form onSubmit={saveProfile}>
            <div className="form-grid">
              <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                <label>Search name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} required />
              </div>
              <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                <label>What agencies should we find?</label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={5}
                  placeholder="Describe the agencies you want to discover. Specify their location, specialization, company size, technologies, ideal characteristics and exclusions."
                />
              </div>
              <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                <label>Target countries</label>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                  {countries.map((c) => (
                    <label key={c.id} style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={config.target_countries.includes(c.id)}
                        onChange={() => toggleCountry(c.id)}
                      />
                      {c.label}
                    </label>
                  ))}
                </div>
              </div>
              <div className="form-field">
                <label>Industry / specialization (optional)</label>
                <input
                  value={config.industry || ""}
                  onChange={(e) => setConfig({ ...config, industry: e.target.value || null })}
                />
              </div>
              <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                <label>Discovery sources</label>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem" }}>
                  {sources.map((s) => (
                    <label key={s.type} style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={config.source_types.includes(s.type)}
                        disabled={s.availability === "not_connected"}
                        onChange={() => toggleSource(s.type)}
                      />
                      {s.label}
                      {s.availability === "not_connected" && (
                        <span style={{ color: "var(--muted)", fontSize: "0.8rem" }}>(not connected)</span>
                      )}
                    </label>
                  ))}
                </div>
              </div>
            </div>

            <button
              type="button"
              className="btn secondary"
              style={{ marginTop: "1rem" }}
              onClick={() => setAdvancedOpen((o) => !o)}
            >
              {advancedOpen ? "Hide" : "Show"} advanced settings
            </button>

            {advancedOpen && (
              <div className="form-grid" style={{ marginTop: "0.75rem" }}>
                <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                  <label>Search keywords (optional override)</label>
                  <input
                    value={config.search_query}
                    onChange={(e) => setConfig({ ...config, search_query: e.target.value })}
                  />
                </div>
                <div className="form-field">
                  <label>Max agencies</label>
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={config.max_agencies}
                    onChange={(e) => setConfig({ ...config, max_agencies: Number(e.target.value) })}
                  />
                </div>
                <div className="form-field">
                  <label>Max pages to crawl</label>
                  <input
                    type="number"
                    min={1}
                    max={200}
                    value={config.max_pages}
                    onChange={(e) => setConfig({ ...config, max_pages: Number(e.target.value) })}
                  />
                </div>
                <div className="form-field">
                  <label>Min case study age (days)</label>
                  <input
                    value={config.min_case_study_age_days ?? ""}
                    onChange={(e) =>
                      setConfig({
                        ...config,
                        min_case_study_age_days: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  />
                </div>
                <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                  <label>URL discovery mode</label>
                  <select
                    value={config.seed_mode}
                    onChange={(e) =>
                      setConfig({
                        ...config,
                        seed_mode: e.target.value as LeadSearchConfig["seed_mode"],
                      })
                    }
                  >
                    <option value="web_and_manual">Public web search + optional manual URLs</option>
                    <option value="manual_only">Manual URLs only (skip web search)</option>
                  </select>
                </div>
                <div className="form-field" style={{ gridColumn: "1 / -1" }}>
                  <label>Additional manual seed URLs (optional)</label>
                  <textarea
                    value={seedUrlsText}
                    onChange={(e) => setSeedUrlsText(e.target.value)}
                    placeholder="Optional — PomLead discovers agencies via public web search. Add URLs only to supplement results."
                  />
                </div>
              </div>
            )}

            <div className="toolbar" style={{ marginTop: "1rem" }}>
              <button type="submit" className="btn" disabled={loading}>
                {loading ? "Saving…" : "Save search"}
              </button>
              <button type="button" className="btn secondary" onClick={previewQueries}>
                Preview generated queries
              </button>
            </div>
          </form>

          {queryPlan && (
            <div style={{ marginTop: "1rem" }}>
              <button
                type="button"
                className="btn secondary"
                onClick={() => setQueriesExpanded((e) => !e)}
              >
                Generated search queries ({queryPlan.queries.length}) · planner: {queryPlan.planner}
              </button>
              {queriesExpanded && (
                <ul style={{ marginTop: "0.5rem", fontSize: "0.9rem" }}>
                  {queryPlan.queries.map((q, i) => (
                    <li key={i}>
                      {q.country_label ? `[${q.country_label}] ` : ""}
                      {q.text}
                    </li>
                  ))}
                </ul>
              )}
              {queryPlan.exclusions.length > 0 && (
                <p style={{ color: "var(--muted)", fontSize: "0.85rem" }}>
                  Exclusions: {queryPlan.exclusions.join("; ")}
                </p>
              )}
            </div>
          )}

          {editId && profileJobs.length > 0 && (
            <div style={{ marginTop: "1.5rem" }}>
              <h4>Previous jobs for this search</h4>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Job</th>
                    <th>Status</th>
                    <th>Web searches</th>
                    <th>Domains</th>
                    <th>Qualified</th>
                    <th>Raw</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {profileJobs.map((j) => (
                    <tr key={j.id}>
                      <td>{j.name}</td>
                      <td>
                        <span className="badge">{j.status}</span>
                      </td>
                      <td>{j.brave_queries_executed}</td>
                      <td>{j.brave_unique_domains}</td>
                      <td>{j.qualified_customers_found ?? j.customers_found}</td>
                      <td>{j.raw_candidates_found ?? "—"}</td>
                      <td>
                        <Link href={`/lead-finder?profile=${editId}&job=${j.id}`} className="btn secondary">
                          Open
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {view === "run" && job && (
        <>
          <div className="panel" style={{ marginBottom: "1rem" }}>
            <div className="toolbar">
              <button
                type="button"
                className="btn secondary"
                onClick={() => {
                  setView("list");
                  router.replace("/lead-finder");
                }}
              >
                ← Saved searches
              </button>
              {activeProfile && (
                <button type="button" className="btn secondary" onClick={() => openEdit(activeProfile.id)}>
                  Edit “{activeProfile.name}”
                </button>
              )}
            </div>
            <h3 style={{ marginTop: 0 }}>
              {job.lead_search_profile_name || job.name}
            </h3>
            <div className="card-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))" }}>
              <div>
                <div className="stat-label">Status</div>
                <div className="badge">{job.status}</div>
              </div>
              <div>
                <div className="stat-label">Progress</div>
                <div>{job.progress_percent}%</div>
              </div>
              <div>
                <div className="stat-label">Web search queries</div>
                <div>{job.brave_queries_executed}</div>
              </div>
              <div>
                <div className="stat-label">Agency domains</div>
                <div>{job.brave_unique_domains}</div>
              </div>
              <div>
                <div className="stat-label">Agencies</div>
                <div>{job.agencies_found}</div>
              </div>
              <div>
                <div className="stat-label">Case studies</div>
                <div>{job.case_studies_found}</div>
              </div>
              <div>
                <div className="stat-label">Qualified clients</div>
                <div>{job.qualified_customers_found ?? job.customers_found}</div>
              </div>
              <div>
                <div className="stat-label">Raw candidates</div>
                <div>{job.raw_candidates_found ?? "—"}</div>
              </div>
            </div>
            {job.progress_message && <p style={{ color: "var(--muted)", marginBottom: 0 }}>{job.progress_message}</p>}
            {job.error_message && <p style={{ color: "var(--danger)" }}>{job.error_message}</p>}
          </div>

          {queryPlan && queryPlan.queries.length > 0 && (
            <div className="panel" style={{ marginBottom: "1rem" }}>
              <button type="button" className="btn secondary" onClick={() => setQueriesExpanded((e) => !e)}>
                Generated search queries ({queryPlan.queries.length})
              </button>
              {queriesExpanded && (
                <ul style={{ marginTop: "0.5rem", fontSize: "0.9rem" }}>
                  {queryPlan.queries.map((q, i) => (
                    <li key={i}>
                      {q.country_label ? `[${q.country_label}] ` : ""}
                      {q.text}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {results.length > 0 && (
            <div className="panel">
              <p style={{ color: "var(--muted)", fontSize: "0.9rem", marginTop: 0 }}>
                Each row is a <strong>potential end-customer company</strong> (your Pomvix target). Agency names
                show where the case study was found — they are not imported as target companies.
              </p>
              <div className="toolbar">
                <h3 style={{ margin: 0 }}>Customer candidates ({results.length})</h3>
                <span style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
                  {importableSelectedCount} compan{importableSelectedCount === 1 ? "y" : "ies"} selected
                </span>
                <button type="button" className="btn secondary" onClick={importSelected} disabled={selected.size === 0}>
                  Add selected companies to CRM
                </button>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th></th>
                    <th>Target company</th>
                    <th>Domain</th>
                    <th>Discovered via</th>
                    <th>CRM</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {results.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selected.has(r.id)}
                          onChange={() => {
                            setSelected((prev) => {
                              const next = new Set(prev);
                              if (next.has(r.id)) next.delete(r.id);
                              else next.add(r.id);
                              return next;
                            });
                          }}
                          disabled={r.import_status === "imported" || r.importable_as_target_company === false}
                          title={
                            r.importable_as_target_company === false
                              ? "Not a qualified end-customer row"
                              : "Select target company"
                          }
                        />
                      </td>
                      <td>{r.customer_name}</td>
                      <td>{r.customer_domain || "—"}</td>
                      <td title={r.agency_name || undefined}>{r.discovered_via || r.agency_name || "—"}</td>
                      <td>
                        <span className="badge">{r.crm_status}</span>
                      </td>
                      <td>
                        <button type="button" className="btn secondary" onClick={() => setEvidence(r)}>
                          Evidence
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {evidence && (
        <div className="modal-backdrop" onClick={() => setEvidence(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>{evidence.customer_name}</h3>
            <p style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
              Target company candidate · Discovered via{" "}
              <strong>{evidence.discovered_via || evidence.agency_name || "agency case study"}</strong>
            </p>
            <p>
              <strong>Case study:</strong>{" "}
              {evidence.case_study_url ? (
                <a href={evidence.case_study_url} target="_blank" rel="noreferrer">
                  {evidence.case_study_url}
                </a>
              ) : (
                "—"
              )}
            </p>
            <p>{evidence.project_description}</p>
            <pre style={{ whiteSpace: "pre-wrap", fontSize: "0.85rem", color: "var(--muted)" }}>
              {evidence.source_excerpt}
            </pre>
            <button type="button" className="btn secondary" onClick={() => setEvidence(null)}>
              Close
            </button>
          </div>
        </div>
      )}
    </>
  );
}

export default function LeadFinderPage() {
  return (
    <>
      <h1 className="page-title">Lead Finder</h1>
      <p style={{ color: "var(--muted)", marginTop: "-0.5rem" }}>
        Describe your target customers in natural language. PomLead researches the public web (like manual Google-style discovery), finds IT agencies and case studies, and extracts client companies as leads. Manual URLs are optional.
      </p>
      <Suspense fallback={<div className="panel">Loading…</div>}>
        <LeadFinderInner />
      </Suspense>
    </>
  );
}
