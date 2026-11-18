"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import "./people-search.css";

type ProviderStatus = {
  provider: string;
  enabled: boolean;
  configured: boolean;
  health_ok: boolean;
  health_message: string | null;
  capabilities: Record<string, boolean>;
};

type PeopleSearchConfig = {
  query_text: string;
  providers: string[];
  target_roles: string[];
  countries: string[];
  industries: string[];
  company_domains: string[];
  company_size_min: number | null;
  company_size_max: number | null;
  technologies: string[];
  max_results_per_provider: number;
  max_enrichment_records: number;
  verify_emails: boolean;
  auto_company_research?: boolean;
  icp_profile_id?: string;
  min_fit_score?: number | null;
};

type SavedSearch = {
  id: number;
  name: string;
  description: string;
  config: PeopleSearchConfig;
  jobs_count: number;
  last_run_at: string | null;
  last_run_status: string | null;
  last_run_results_count: number | null;
};

type JobProgress = {
  current_stage: string;
  found_count: number;
  processed_count: number;
  provider_statuses: Record<string, string>;
  last_updated_at: string | null;
};

type Job = {
  id: number;
  status: string;
  progress_percent: number;
  progress_message: string | null;
  progress: JobProgress;
  results_count: number;
  error_message: string | null;
  config: Record<string, unknown>;
  people_search_profile_id: number | null;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string;
  created_at: string;
};

type Result = {
  id: number;
  person_key: string;
  full_name: string | null;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  company_name: string | null;
  company_domain: string | null;
  country: string | null;
  linkedin_url: string | null;
  email: string | null;
  email_status: string;
  email_verification_status: string | null;
  providers: string[];
  lead_score: number | null;
  lead_score_explanation: string | null;
  enrichment_status: string;
  import_status: string;
  company_fit_score?: number | null;
  company_qualification?: string | null;
  company_research_status?: string | null;
  company_research_result_id?: number | null;
};

type CompanyResearchProgress = {
  current_stage: string;
  current_stage_label: string;
  current_company: string | null;
  total_companies: number;
  processed_companies: number;
  successful: number;
  failed: number;
  needs_review: number;
  strong_fit: number;
  potential_fit: number;
  last_updated_at: string | null;
};

type CompanyResearchJob = {
  id: number;
  people_search_job_id: number;
  status: string;
  error_message: string | null;
  progress: CompanyResearchProgress;
  total_companies: number;
  processed_companies: number;
};

type CompanyResearchDetail = {
  id: number;
  original_name: string | null;
  website_url: string | null;
  resolved_domain: string | null;
  country: string | null;
  research_status: string;
  qualification: string | null;
  company_fit_score: number | null;
  qualification_detail: Record<string, unknown>;
  evidence: Array<{ claim: string; source_url?: string | null; excerpt?: string | null }>;
  fetch_summary: Record<string, unknown>;
  researched_at: string | null;
};

const ALL_PROVIDERS = ["prospeo", "hunter", "apollo", "snov"] as const;

const PROVIDER_LABELS: Record<string, string> = {
  prospeo: "Prospeo",
  hunter: "Hunter",
  apollo: "Apollo.io",
  snov: "Snov.io",
};

const PROVIDER_INFO: Record<
  string,
  { title: string; description: string; note?: string }
> = {
  prospeo: {
    title: "Prospeo",
    description: "Primary people search — filter by job title, geography, industry, and company attributes.",
  },
  hunter: {
    title: "Hunter",
    description: "Domain Search on known company domains only. Does not discover people by country or title alone.",
    note: "Add company domains below, or use Hunter later for email finder / verification during enrichment.",
  },
  apollo: {
    title: "Apollo.io",
    description: "Optional people search. May require a paid Apollo plan for full results.",
  },
  snov: {
    title: "Snov.io",
    description: "Optional people search provider when configured in Integrations.",
  },
};

const ROLE_OPTIONS = [
  "founder",
  "co_founder",
  "ceo",
  "cto",
  "coo",
  "cpo",
  "vp_engineering",
  "head_engineering",
  "vp_product",
  "head_product",
];

const DEFAULT_CONFIG: PeopleSearchConfig = {
  query_text: "",
  providers: ["prospeo"],
  target_roles: [],
  countries: [],
  industries: [],
  company_domains: [],
  company_size_min: null,
  company_size_max: null,
  technologies: [],
  max_results_per_provider: 25,
  max_enrichment_records: 25,
  verify_emails: true,
  auto_company_research: false,
  icp_profile_id: "pomvix_default",
};

const TERMINAL = new Set(["completed", "failed", "cancelled"]);

function stageLabel(stage: string): string {
  const map: Record<string, string> = {
    queued: "Queued",
    initializing: "Initializing",
    planning: "Planning criteria",
    searching: "Searching providers",
    normalizing: "Normalizing results",
    deduplicating: "Deduplicating",
    saving_results: "Saving results",
    completed: "Completed",
    failed: "Failed",
  };
  return map[stage] || stage.replace(/_/g, " ");
}

function formatDuration(start: string | null, end: string | null): string {
  if (!start) return "—";
  const a = new Date(start).getTime();
  const b = end ? new Date(end).getTime() : Date.now();
  const sec = Math.max(0, Math.floor((b - a) / 1000));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return m > 0 ? `${m}m ${s}s` : `${s}s`;
}

function qualificationBadge(q: string | null | undefined): { label: string; className: string } {
  if (!q) return { label: "Not researched", className: "badge" };
  const map: Record<string, string> = {
    strong_fit: "Strong fit",
    potential_fit: "Potential",
    weak_fit: "Weak",
    not_a_fit: "Not a fit",
    needs_review: "Needs review",
  };
  const cls =
    q === "strong_fit"
      ? "badge badge-success"
      : q === "potential_fit"
        ? "badge badge-success"
        : q === "needs_review"
          ? "badge"
          : q === "not_a_fit"
            ? "badge badge-danger"
            : "badge";
  return { label: map[q] || q.replace(/_/g, " "), className: cls };
}

function companyStageLabel(stage: string): string {
  const map: Record<string, string> = {
    collecting_companies: "Collecting unique companies",
    resolving_websites: "Resolving websites",
    fetching_public_info: "Fetching public pages",
    analyzing_profiles: "Analyzing profiles",
    evaluating_icp: "Evaluating ICP fit",
    saving_results: "Saving results",
    completed: "Completed",
    failed: "Failed",
    queued: "Queued",
  };
  return map[stage] || stage.replace(/_/g, " ");
}

function formatRoles(roles: string[]): string {
  if (!roles.length) return "Auto from query";
  return roles.map((r) => r.replace(/_/g, " ")).join(", ");
}

function providerConnection(st: ProviderStatus | undefined): { label: string; className: string } {
  if (!st || !st.enabled || !st.configured) {
    return { label: "Not connected", className: "badge badge-danger" };
  }
  if (!st.health_ok) {
    return { label: "Configured — check health", className: "badge" };
  }
  return { label: "Connected", className: "badge badge-success" };
}

function parseList(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((x) => x.trim())
    .filter(Boolean);
}

export default function PeopleSearchPage() {
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [savedSearches, setSavedSearches] = useState<SavedSearch[]>([]);
  const [editId, setEditId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [config, setConfig] = useState<PeopleSearchConfig>(DEFAULT_CONFIG);
  const [domainsText, setDomainsText] = useState("");
  const [countriesText, setCountriesText] = useState("");
  const [industriesText, setIndustriesText] = useState("");
  const [technologiesText, setTechnologiesText] = useState("");

  const [activeProfileId, setActiveProfileId] = useState<number | null>(null);
  const [runHistory, setRunHistory] = useState<Job[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [filterProvider, setFilterProvider] = useState("");
  const [minScore, setMinScore] = useState<number | "">("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [confirmRun, setConfirmRun] = useState(false);
  const [creditEstimate, setCreditEstimate] = useState<Record<string, number> | null>(null);
  const [creditNotes, setCreditNotes] = useState<string | null>(null);
  const [confirmEnrich, setConfirmEnrich] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [companyResearch, setCompanyResearch] = useState<CompanyResearchJob | null>(null);
  const [filterQualification, setFilterQualification] = useState("");
  const [companyDetail, setCompanyDetail] = useState<CompanyResearchDetail | null>(null);
  const [companyPeople, setCompanyPeople] = useState<Array<{ id: number; full_name: string | null; job_title: string | null; lead_score: number | null }>>([]);

  useEffect(() => {
    if (job && TERMINAL.has(job.status)) {
      refreshJob(job.id, false).catch(() => {});
    }
  }, [filterQualification, filterProvider, minScore]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadSaved = useCallback(async () => {
    const list = await apiFetch<SavedSearch[]>("/api/v1/people-search/saved-searches");
    setSavedSearches(list);
  }, []);

  useEffect(() => {
    apiFetch<ProviderStatus[]>("/api/v1/people-search/providers").then(setProviders).catch(() => {});
    loadSaved().catch(() => {});
  }, [loadSaved]);

  const runWarnings = useMemo(() => {
    const w: string[] = [];
    if (config.providers.includes("hunter") && !domainsText.trim()) {
      w.push("Hunter Domain Search will be skipped until company domains are provided.");
    }
    if (config.providers.includes("prospeo") && parseList(industriesText).length > 0) {
      w.push("Industry filters may require a paid Prospeo plan.");
    }
    return w;
  }, [config.providers, industriesText, domainsText]);

  function syncConfigFromForm(base: PeopleSearchConfig): PeopleSearchConfig {
    return {
      ...base,
      company_domains: parseList(domainsText),
      countries: parseList(countriesText),
      industries: parseList(industriesText),
      technologies: parseList(technologiesText),
    };
  }

  function openNew() {
    setEditId(null);
    setActiveProfileId(null);
    setName("");
    setDescription("");
    setConfig({ ...DEFAULT_CONFIG, providers: ["prospeo"] });
    setDomainsText("");
    setCountriesText("");
    setIndustriesText("");
    setTechnologiesText("");
    setJob(null);
    setResults([]);
    setRunHistory([]);
    setConfirmRun(false);
    setEditorOpen(true);
  }

  function closeEditor() {
    setEditorOpen(false);
    setError(null);
  }

  async function openProfile(id: number) {
    const p = await apiFetch<SavedSearch>(`/api/v1/people-search/saved-searches/${id}`);
    setEditId(p.id);
    setActiveProfileId(p.id);
    setName(p.name);
    setDescription(p.description);
    setConfig(p.config);
    setDomainsText(p.config.company_domains.join(", "));
    setCountriesText(p.config.countries.join(", "));
    setIndustriesText(p.config.industries.join(", "));
    setTechnologiesText(p.config.technologies.join(", "));
    const hist = await apiFetch<{ items: Job[] }>(`/api/v1/people-search/saved-searches/${id}/jobs`);
    setRunHistory(hist.items);
    setJob(null);
    setResults([]);
    setEditorOpen(true);
  }

  async function saveProfile(andRun: boolean) {
    setError(null);
    const payload = {
      name: name.trim() || "Untitled search",
      description: description.trim(),
      config: syncConfigFromForm(config),
    };
    if (payload.config.query_text.length < 3) {
      setError("Search query must be at least 3 characters.");
      return;
    }
    setLoading(true);
    try {
      let saved: SavedSearch;
      if (editId) {
        saved = await apiFetch<SavedSearch>(`/api/v1/people-search/saved-searches/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
      } else {
        saved = await apiFetch<SavedSearch>("/api/v1/people-search/saved-searches", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setEditId(saved.id);
      }
      setActiveProfileId(saved.id);
      await loadSaved();
      if (andRun) {
        if (!confirmRun) {
          setError("Confirm providers before Save & run.");
          return;
        }
        await runSavedSearch(saved.id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setLoading(false);
    }
  }

  async function duplicateProfile(id: number) {
    const dup = await apiFetch<SavedSearch>(`/api/v1/people-search/saved-searches/${id}/duplicate`, {
      method: "POST",
    });
    await loadSaved();
    await openProfile(dup.id);
  }

  async function deleteProfile(id: number, profileName: string) {
    if (!window.confirm(`Delete saved search “${profileName}”? Job history is kept but unlinked.`)) return;
    await apiFetch(`/api/v1/people-search/saved-searches/${id}`, { method: "DELETE" });
    await loadSaved();
    if (editId === id) openNew();
  }

  const refreshJob = useCallback(
    async (jobId: number, poll = false) => {
      const j = await apiFetch<Job>(`/api/v1/people-search/jobs/${jobId}`);
      setJob(j);
      const active = !TERMINAL.has(j.status);
      if (poll && active) {
        window.setTimeout(() => refreshJob(jobId, true), 2500);
        return;
      }
      let q = `/api/v1/people-search/jobs/${jobId}/results?page_size=200`;
      if (filterProvider) q += `&provider=${encodeURIComponent(filterProvider)}`;
      if (minScore !== "") q += `&min_score=${minScore}`;
      if (filterQualification) q += `&company_qualification=${encodeURIComponent(filterQualification)}`;
      const res = await apiFetch<{ items: Result[] }>(q);
      setResults(res.items);
      const cr = await apiFetch<CompanyResearchJob | null>(
        `/api/v1/people-search/jobs/${jobId}/company-research`
      );
      setCompanyResearch(cr);
      if (cr && !TERMINAL.has(cr.status)) {
        window.setTimeout(() => refreshJob(jobId, false), 2500);
      }
      setLoading(false);
      if (j.error_message) setError(j.error_message);
      if (activeProfileId) {
        const hist = await apiFetch<{ items: Job[] }>(
          `/api/v1/people-search/saved-searches/${activeProfileId}/jobs`
        );
        setRunHistory(hist.items);
      }
    },
    [filterProvider, minScore, activeProfileId, filterQualification]
  );

  async function analyzeCompanies(force = false) {
    if (!job) return;
    setLoading(true);
    try {
      const cr = await apiFetch<CompanyResearchJob>(
        `/api/v1/people-search/jobs/${job.id}/company-research/analyze`,
        { method: "POST", body: JSON.stringify({ force_rerun: force }) }
      );
      setCompanyResearch(cr);
      await refreshJob(job.id, false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Company analysis failed");
    } finally {
      setLoading(false);
    }
  }

  async function openCompanyDetail(resultId: number | null | undefined) {
    if (!job || !resultId) {
      setCompanyDetail(null);
      setCompanyPeople([]);
      return;
    }
    const detail = await apiFetch<CompanyResearchDetail>(
      `/api/v1/people-search/jobs/${job.id}/company-research/companies/${resultId}`
    );
    const people = await apiFetch<
      Array<{ id: number; full_name: string | null; job_title: string | null; lead_score: number | null }>
    >(`/api/v1/people-search/jobs/${job.id}/company-research/companies/${resultId}/people`);
    setCompanyDetail(detail);
    setCompanyPeople(people);
  }

  async function runFromCard(p: SavedSearch) {
    if (!window.confirm(`Run “${p.name}”? Selected providers may consume credits.`)) return;
    setActiveProfileId(p.id);
    setConfirmRun(true);
    await runSavedSearch(p.id);
  }

  async function runSavedSearch(profileId: number) {
    if (!confirmRun) {
      setError("Confirm providers and credit warnings before running.");
      return;
    }
    setError(null);
    setLoading(true);
    setResults([]);
    setCreditEstimate(null);
    try {
      const created = await apiFetch<Job>(`/api/v1/people-search/saved-searches/${profileId}/run`, {
        method: "POST",
        body: JSON.stringify({ auto_start: true, confirm_providers: true }),
      });
      setJob(created);
      await refreshJob(created.id, !TERMINAL.has(created.status));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Run failed");
      setLoading(false);
    }
  }

  async function openRun(jobId: number) {
    setLoading(true);
    setResults([]);
    setSelected(new Set());
    await refreshJob(jobId, true);
  }

  async function estimateCredits() {
    if (!job || selected.size === 0) return;
    const est = await apiFetch<{ estimated_credits: Record<string, number>; estimate_notes?: string }>(
      `/api/v1/people-search/jobs/${job.id}/enrichment/estimate`,
      { method: "POST", body: JSON.stringify({ result_ids: Array.from(selected) }) }
    );
    setCreditEstimate(est.estimated_credits);
    setCreditNotes(est.estimate_notes || null);
  }

  async function runEnrichment() {
    if (!job || !confirmEnrich || selected.size === 0) return;
    setLoading(true);
    try {
      await apiFetch(`/api/v1/people-search/jobs/${job.id}/enrichment`, {
        method: "POST",
        body: JSON.stringify({ result_ids: Array.from(selected), user_confirmed: true }),
      });
      await refreshJob(job.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enrichment failed");
    } finally {
      setLoading(false);
    }
  }

  async function importSelected() {
    if (selected.size === 0) return;
    await apiFetch("/api/v1/people-search/results/import", {
      method: "POST",
      body: JSON.stringify({ result_ids: Array.from(selected) }),
    });
    if (job) await refreshJob(job.id);
  }

  function toggleProvider(id: string) {
    setConfig((prev) => {
      const set = new Set(prev.providers);
      if (set.has(id)) set.delete(id);
      else set.add(id);
      return { ...prev, providers: Array.from(set) };
    });
  }

  function toggleRole(role: string) {
    setConfig((prev) => {
      const set = new Set(prev.target_roles);
      if (set.has(role)) set.delete(role);
      else set.add(role);
      return { ...prev, target_roles: Array.from(set) };
    });
  }

  const showProgress = job && !TERMINAL.has(job.status);

  return (
    <div className="page page-people-search">
      <header className="page-header">
        <div>
          <h1>People Search</h1>
          <p className="page-subtitle">
            Create reusable search strategies, run jobs with live progress, and review results per run. Paid enrichment
            always requires a separate confirmation.
          </p>
        </div>
        <Link href="/settings/integrations" className="btn secondary btn-sm">
          Integration settings
        </Link>
      </header>

      {error ? <div className="error-banner">{error}</div> : null}

      <section className="card">
        <div className="ps-section-header">
          <div>
            <h2>Saved searches</h2>
            <p className="ps-section-lead">Each strategy stores providers, geography, and roles. Every run creates a separate job.</p>
          </div>
          <button type="button" className="btn" onClick={openNew}>
            New saved search
          </button>
        </div>
        {savedSearches.length === 0 ? (
          <div className="ps-empty">
            <h3>No saved searches yet</h3>
            <p>Define who you want to find, which providers to use, and optional company domains — then save and run when ready.</p>
            <button type="button" className="btn" onClick={openNew}>
              Create your first strategy
            </button>
          </div>
        ) : (
          <div className="ps-strategy-grid">
            {savedSearches.map((p) => (
              <article
                key={p.id}
                className={`ps-strategy-card${activeProfileId === p.id ? " ps-strategy-card-active" : ""}`}
              >
                <h3 className="ps-strategy-title">{p.name}</h3>
                {p.description ? <p className="ps-strategy-desc">{p.description}</p> : null}
                <div className="ps-strategy-meta">
                  <div className="ps-strategy-meta-row">
                    <span>
                      <strong>Geo:</strong> {p.config.countries.join(", ") || "From query"}
                    </span>
                  </div>
                  <div className="ps-strategy-meta-row">
                    <span>
                      <strong>Roles:</strong> {formatRoles(p.config.target_roles)}
                    </span>
                  </div>
                  <div className="ps-strategy-meta-row">
                    <span>
                      <strong>Providers:</strong> {p.config.providers.join(", ")}
                    </span>
                  </div>
                  <div className="ps-strategy-meta-row">
                    <span>
                      <strong>Last run:</strong>{" "}
                      {p.last_run_at
                        ? `${p.last_run_status ?? "—"} · ${p.last_run_results_count ?? 0} people · ${new Date(p.last_run_at).toLocaleString()}`
                        : "Never run"}
                    </span>
                  </div>
                </div>
                <div className="ps-strategy-actions">
                  <button type="button" className="btn btn-sm" disabled={loading} onClick={() => runFromCard(p)}>
                    Run
                  </button>
                  <button type="button" className="btn secondary btn-sm" onClick={() => openProfile(p.id)}>
                    Edit
                  </button>
                  <button type="button" className="btn secondary btn-sm" onClick={() => duplicateProfile(p.id)}>
                    Duplicate
                  </button>
                  <button type="button" className="btn secondary btn-sm" onClick={() => deleteProfile(p.id, p.name)}>
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {editorOpen ? (
        <section className="card">
          <div className="ps-section-header">
            <div>
              <h2>{editId ? "Edit saved search" : "New saved search"}</h2>
              <p className="ps-section-lead">Configure your audience and providers, then save or save and run.</p>
            </div>
          </div>

          <div className="ps-form-section">
            <h3 className="ps-form-section-title">Basic information</h3>
            <p className="ps-form-section-desc">Name this strategy and describe who you want to find in natural language.</p>
            <label className="form-field">
              Search name
              <input className="input-control" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Germany B2B SaaS founders" />
            </label>
            <label className="form-field">
              Short description
              <input className="input-control" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional note for your team" />
            </label>
            <label className="form-field">
              Natural-language search query
              <textarea
                className="input-control"
                rows={4}
                value={config.query_text}
                onChange={(e) => setConfig({ ...config, query_text: e.target.value })}
                placeholder="Find CTOs and founders at B2B SaaS companies in Germany…"
              />
            </label>
          </div>

          <div className="ps-form-section">
            <h3 className="ps-form-section-title">Target audience</h3>
            <p className="ps-form-section-desc">Structured filters supplement the query. Leave roles empty to infer titles from the query text.</p>
            <label className="form-field">
              Countries / geography
              <input
                className="input-control"
                value={countriesText}
                onChange={(e) => setCountriesText(e.target.value)}
                placeholder="Germany, United States, Netherlands"
              />
              <span className="field-hint">Comma or newline separated. Overrides countries parsed from the query when set.</span>
            </label>
            <div className="form-field">
              <span>Job titles / roles</span>
              <div className="checkbox-grid">
                {ROLE_OPTIONS.map((r) => (
                  <label key={r} className="checkbox-row">
                    <input type="checkbox" checked={config.target_roles.includes(r)} onChange={() => toggleRole(r)} />
                    <span>{r.replace(/_/g, " ")}</span>
                  </label>
                ))}
              </div>
            </div>
            <label className="form-field">
              Industries
              <input className="input-control" value={industriesText} onChange={(e) => setIndustriesText(e.target.value)} placeholder="saas, artificial intelligence" />
              <span className="field-hint">May require a paid Prospeo plan when used with Prospeo.</span>
            </label>
            <label className="form-field">
              Technologies
              <input className="input-control" value={technologiesText} onChange={(e) => setTechnologiesText(e.target.value)} placeholder="Optional" />
            </label>
          </div>

          <div className="ps-form-section">
            <h3 className="ps-form-section-title">Providers</h3>
            <p className="ps-form-section-desc">Select who runs the search. Hunter is not a global people database — it needs domains (below).</p>
            <div className="ps-provider-list">
              {ALL_PROVIDERS.map((id) => {
                const st = providers.find((p) => p.provider === id);
                const info = PROVIDER_INFO[id];
                const conn = providerConnection(st);
                return (
                  <label key={id} className="ps-provider-option">
                    <input type="checkbox" checked={config.providers.includes(id)} onChange={() => toggleProvider(id)} />
                    <span className="ps-provider-copy">
                      <span className="ps-provider-name">{info?.title ?? PROVIDER_LABELS[id] ?? id}</span>
                      <span className="ps-provider-desc">{info?.description}</span>
                      {info?.note ? <span className="ps-provider-desc">{info.note}</span> : null}
                      <span className={`ps-provider-status ${conn.className}`}>{conn.label}</span>
                    </span>
                  </label>
                );
              })}
            </div>
            {runWarnings.length > 0 ? (
              <ul className="ps-notice-list">
                {runWarnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            ) : null}
          </div>

          <div className="ps-form-section">
            <h3 className="ps-form-section-title">Company domains</h3>
            <p className="ps-form-section-desc">Optional for Prospeo. Required for Hunter Domain Search (not for people-by-country search).</p>
            <label className="form-field">
              Domains
              <input
                className="input-control"
                value={domainsText}
                onChange={(e) => setDomainsText(e.target.value)}
                placeholder="vinted.com, deliveryhero.com"
              />
            </label>
          </div>

          <div className="ps-form-section">
            <h3 className="ps-form-section-title">Company research (ICP)</h3>
            <p className="ps-form-section-desc">
              After people search completes, PomLead can research each unique company on public websites and score fit for
              Pomvix. No paid enrichment APIs are used.
            </p>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={Boolean(config.auto_company_research)}
                onChange={(e) => setConfig({ ...config, auto_company_research: e.target.checked })}
              />
              <span>Automatically analyze companies after People Search completes</span>
            </label>
          </div>

          <div className="ps-confirm-row">
            <label className="checkbox-row">
              <input type="checkbox" checked={confirmRun} onChange={(e) => setConfirmRun(e.target.checked)} />
              <span>I reviewed providers and understand search may consume provider credits</span>
            </label>
          </div>

          <div className="ps-form-footer">
            <button type="button" className="btn" disabled={loading} onClick={() => saveProfile(false)}>
              Save search
            </button>
            <button type="button" className="btn" disabled={loading} onClick={() => saveProfile(true)}>
              Save &amp; run
            </button>
            {activeProfileId ? (
              <button type="button" className="btn secondary" disabled={loading || !confirmRun} onClick={() => runSavedSearch(activeProfileId)}>
                Run search
              </button>
            ) : null}
            <button type="button" className="btn secondary" disabled={loading} onClick={closeEditor}>
              Cancel
            </button>
          </div>
        </section>
      ) : null}

      {activeProfileId && runHistory.length > 0 ? (
        <section className="card">
          <h2>Search history</h2>
          <p className="ps-section-lead" style={{ marginBottom: "1rem" }}>
            Previous runs for this strategy. Results stay tied to each job.
          </p>
          <div className="ps-history-list">
            {runHistory.map((j) => (
              <div key={j.id} className="ps-history-row">
                <div className="ps-history-main">
                  <strong>Job #{j.id}</strong>
                  <div className="ps-history-meta">
                    {new Date(j.created_at).toLocaleString()} ·{" "}
                    <span className="ps-status-badge">{j.status}</span> · {j.results_count} people
                    {j.progress?.current_stage ? ` · ${stageLabel(j.progress.current_stage)}` : null}
                  </div>
                  {j.error_message ? <div className="field-error">{j.error_message}</div> : null}
                </div>
                <button type="button" className="btn secondary btn-sm" onClick={() => openRun(j.id)}>
                  Open results
                </button>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {job ? (
        <section className="card">
          <h2>
            Job #{job.id}{" "}
            <span className="badge ps-status-badge">{job.status}</span>
          </h2>
          {showProgress ? (
            <div className="ps-progress-card progress-block">
              <div className="progress-indeterminate" aria-hidden />
              <p className="ps-progress-title">
                <strong>{stageLabel(job.progress?.current_stage || "queued")}</strong>
                {job.progress_message ? ` — ${job.progress_message}` : null}
              </p>
              <p className="settings-meta-text">
                Elapsed: {formatDuration(job.started_at, job.finished_at)} · Found:{" "}
                {job.progress?.found_count ?? job.results_count}
                {job.progress?.processed_count ? ` · Provider requests: ${job.progress.processed_count}` : null}
                {job.progress?.last_updated_at
                  ? ` · Updated ${new Date(job.progress.last_updated_at).toLocaleTimeString()}`
                  : null}
              </p>
              {job.progress?.provider_statuses && Object.keys(job.progress.provider_statuses).length > 0 ? (
                <ul className="ps-notice-list">
                  {Object.entries(job.progress.provider_statuses).map(([p, st]) => (
                    <li key={p}>
                      {p}: {st}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : (
            <p className="settings-meta-text">
              {job.progress_message || stageLabel(job.progress?.current_stage || job.status)} · {job.results_count}{" "}
              unique people · Duration {formatDuration(job.started_at, job.finished_at)}
            </p>
          )}
          {Array.isArray(job.config?.filter_warnings) && (job.config.filter_warnings as string[]).length > 0 ? (
            <ul className="ps-notice-list">
              {(job.config.filter_warnings as string[]).map((w) => (
                <li key={w.slice(0, 48)}>{w}</li>
              ))}
            </ul>
          ) : null}
          {job.status === "completed" ? (
            <div className="ps-company-research-bar">
              <button type="button" className="btn secondary btn-sm" disabled={loading} onClick={() => analyzeCompanies(false)}>
                Analyze companies
              </button>
              {companyResearch ? (
                <button type="button" className="btn secondary btn-sm" disabled={loading} onClick={() => analyzeCompanies(true)}>
                  Re-research
                </button>
              ) : null}
            </div>
          ) : null}
          {companyResearch ? (
            <div className="ps-progress-card progress-block" style={{ marginTop: "1rem" }}>
              <p className="ps-progress-title">
                <strong>Company research</strong>{" "}
                <span className="badge ps-status-badge">{companyResearch.status}</span>
              </p>
              <p className="settings-meta-text">
                {companyStageLabel(companyResearch.progress.current_stage)} ·{" "}
                {companyResearch.progress.processed_companies}/{companyResearch.progress.total_companies || companyResearch.total_companies}{" "}
                companies
                {companyResearch.progress.current_company
                  ? ` · Current: ${companyResearch.progress.current_company}`
                  : null}
              </p>
              <p className="settings-meta-text">
                Strong fit: {companyResearch.progress.strong_fit} · Potential: {companyResearch.progress.potential_fit} ·
                Needs review: {companyResearch.progress.needs_review} · Failed: {companyResearch.progress.failed}
              </p>
              {companyResearch.error_message ? (
                <div className="field-error">{companyResearch.error_message}</div>
              ) : null}
            </div>
          ) : job.status === "completed" ? (
            <p className="settings-meta-text" style={{ marginTop: "0.75rem" }}>
              No company research yet. Use Analyze companies to qualify unique companies from this job (e.g. Job #{job.id}).
            </p>
          ) : null}
        </section>
      ) : null}

      {results.length > 0 && job ? (
        <section className="card">
          <div className="ps-results-toolbar">
            <h2>Results for job #{job.id} ({results.length})</h2>
            <select className="input-control" value={filterProvider} onChange={(e) => setFilterProvider(e.target.value)}>
              <option value="">All providers</option>
              {ALL_PROVIDERS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <select
              className="input-control"
              value={filterQualification}
              onChange={(e) => setFilterQualification(e.target.value)}
            >
              <option value="">All company qualifications</option>
              <option value="strong_fit">Strong fit</option>
              <option value="potential_fit">Potential fit</option>
              <option value="weak_fit">Weak fit</option>
              <option value="not_a_fit">Not a fit</option>
              <option value="needs_review">Needs review</option>
              <option value="not_researched">Not yet researched</option>
            </select>
            <button type="button" className="btn secondary btn-sm" onClick={() => refreshJob(job.id)}>
              Refresh
            </button>
          </div>
          <div className="form-actions">
            <button type="button" className="btn secondary btn-sm" disabled={selected.size === 0} onClick={estimateCredits}>
              Estimate enrichment credits
            </button>
            <label className="checkbox-row">
              <input type="checkbox" checked={confirmEnrich} onChange={(e) => setConfirmEnrich(e.target.checked)} />
              <span>I confirm credit-consuming enrichment</span>
            </label>
            <button type="button" className="btn btn-sm" disabled={!confirmEnrich || selected.size === 0} onClick={runEnrichment}>
              Enrich selected
            </button>
            <button type="button" className="btn secondary btn-sm" disabled={selected.size === 0} onClick={importSelected}>
              Import to CRM
            </button>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 40 }} />
                <th>Name</th>
                <th>Title</th>
                <th>Company</th>
                <th>ICP</th>
                <th>Email</th>
                <th>Person score</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => {
                const badge = qualificationBadge(r.company_qualification);
                return (
                <tr key={r.person_key}>
                  <td>
                    <label className="checkbox-row" style={{ margin: 0, padding: 0 }}>
                      <input
                        type="checkbox"
                        checked={selected.has(r.id)}
                        onChange={(e) => {
                          setSelected((prev) => {
                            const next = new Set(prev);
                            if (e.target.checked) next.add(r.id);
                            else next.delete(r.id);
                            return next;
                          });
                        }}
                      />
                    </label>
                  </td>
                  <td>{r.full_name || `${r.first_name || ""} ${r.last_name || ""}`.trim()}</td>
                  <td>{r.job_title}</td>
                  <td>
                    <button
                      type="button"
                      className="ps-link-btn"
                      onClick={() => openCompanyDetail(r.company_research_result_id)}
                    >
                      {r.company_name}
                    </button>
                  </td>
                  <td>
                    <span className={badge.className} title={r.company_research_status || undefined}>
                      {r.company_fit_score != null ? `${r.company_fit_score} · ` : ""}
                      {badge.label}
                    </span>
                  </td>
                  <td>{r.email || "—"}</td>
                  <td>{r.lead_score ?? "—"}</td>
                </tr>
              );
              })}
            </tbody>
          </table>
          {companyDetail ? (
            <div className="ps-company-panel">
              <div className="ps-company-panel-header">
                <h3>{companyDetail.original_name || "Company"}</h3>
                <button type="button" className="btn secondary btn-sm" onClick={() => openCompanyDetail(null)}>
                  Close
                </button>
              </div>
              <p className="settings-meta-text">
                {companyDetail.website_url ? (
                  <a href={companyDetail.website_url} target="_blank" rel="noreferrer">
                    {companyDetail.resolved_domain || companyDetail.website_url}
                  </a>
                ) : (
                  "Website unresolved"
                )}{" "}
                · Fit score: {companyDetail.company_fit_score ?? "—"} ·{" "}
                {qualificationBadge(companyDetail.qualification).label}
              </p>
              {typeof companyDetail.qualification_detail?.business_summary === "string" ? (
                <p>{companyDetail.qualification_detail.business_summary as string}</p>
              ) : null}
              {Array.isArray(companyDetail.qualification_detail?.reasons_for_fit) ? (
                <div>
                  <strong>Reasons for fit</strong>
                  <ul className="ps-notice-list">
                    {(companyDetail.qualification_detail.reasons_for_fit as string[]).map((x) => (
                      <li key={x.slice(0, 40)}>{x}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {Array.isArray(companyDetail.qualification_detail?.risks) ? (
                <div>
                  <strong>Risks</strong>
                  <ul className="ps-notice-list">
                    {(companyDetail.qualification_detail.risks as string[]).map((x) => (
                      <li key={x.slice(0, 40)}>{x}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {companyDetail.evidence?.length ? (
                <div>
                  <strong>Sources</strong>
                  <ul className="ps-notice-list">
                    {companyDetail.evidence.map((ev, i) => (
                      <li key={i}>
                        {ev.source_url ? (
                          <a href={ev.source_url} target="_blank" rel="noreferrer">
                            {ev.claim}
                          </a>
                        ) : (
                          ev.claim
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {companyPeople.length ? (
                <div>
                  <strong>Decision-makers in this job</strong>
                  <ul className="ps-notice-list">
                    {companyPeople.map((p) => (
                      <li key={p.id}>
                        {p.full_name} · {p.job_title || "—"} · person score {p.lead_score ?? "—"}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
