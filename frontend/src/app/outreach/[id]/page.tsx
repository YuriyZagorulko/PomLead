"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { Banners, Pager } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { useLookups } from "@/components/crm/useLookups";
import { OUTREACH_STATUSES, outreachGenerateLabel } from "@/lib/crm-logic";
import { Tag } from "@/lib/crm";

type Company = {
  id: number;
  name: string;
  description: string | null;
  outreach_instructions: string | null;
  followup_instructions: string | null;
  followup_enabled: boolean;
  followup_stages: number;
  followup_days: number[];
  mark_open_as_reached: boolean;
  people_count: number;
};
type Member = {
  id: number;
  person_id: number;
  name: string;
  job_title: string | null;
  employer: string | null;
  country: string | null;
  linkedin_url: string | null;
  linkedin_verified: boolean;
  status: string;
  message_generated: boolean;
  message_id: number | null;
  message_body: string | null;
  message_version: number | null;
  generation_status: "none" | "generated" | "pending" | "failed";
  generation_error: string | null;
};
type Message = {
  id: number;
  member_id: number;
  person_id: number;
  name: string;
  job_title: string | null;
  employer: string | null;
  linkedin_url: string | null;
  body: string;
  status: string;
  created_at: string;
  version: number;
};
type Job = { id: number; status: string; total: number; generated: number; failed: number; pending: number; skipped: number };
type Filters = { linkedin: string; q: string; job_title: string; country: string; company: string; industry_id: string; tag_id: string; status: string; contacted: string; generated: string };
type SortField = "name" | "position" | "employer" | "country" | "linkedin" | "verified" | "status" | "message";

const emptyFilters: Filters = { linkedin: "verified", q: "", job_title: "", country: "", company: "", industry_id: "", tag_id: "", status: "", contacted: "", generated: "" };
const PAGE_SIZE_OPTIONS = [25, 50, 100] as const;
const MESSAGE_PREVIEW_LEN = 120;

function SortLabel({ field, label, sort, direction, onSort }: { field: SortField; label: string; sort: SortField; direction: "asc" | "desc"; onSort: (field: SortField) => void }) {
  return (
    <button type="button" className="th-sort" onClick={() => onSort(field)}>
      {label}
      {sort === field ? <span className="sort-icon">{direction === "asc" ? "↑" : "↓"}</span> : null}
    </button>
  );
}

function MessageCell({
  person,
  onRetry,
}: {
  person: Member;
  onRetry: (personId: number) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const body = person.message_body || "";

  if (person.generation_status === "pending") {
    return (
      <div className="message-cell">
        <span className="badge">Generating…</span>
      </div>
    );
  }

  if (person.generation_status === "failed") {
    return (
      <div className="message-cell">
        <span className="badge warn">Failed</span>
        {person.generation_error ? <p className="cell-sub">{person.generation_error}</p> : null}
        <button type="button" className="btn secondary btn-sm" onClick={() => onRetry(person.person_id)}>
          Retry
        </button>
      </div>
    );
  }

  if (!body) {
    return <span className="cell-sub">Not generated</span>;
  }

  const preview = body.length > MESSAGE_PREVIEW_LEN ? `${body.slice(0, MESSAGE_PREVIEW_LEN)}…` : body;
  return (
    <div className="message-cell">
      <span className="cell-sub">v{person.message_version ?? 1}</span>
      <p>{expanded ? body : preview}</p>
      <div className="row-actions">
        <button type="button" className="btn secondary btn-sm" onClick={() => setExpanded((value) => !value)}>
          {expanded ? "Collapse" : "View full"}
        </button>
        <button type="button" className="btn secondary btn-sm" onClick={() => void navigator.clipboard.writeText(body)}>
          Copy
        </button>
      </div>
    </div>
  );
}

export default function OutreachCompanyPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const lookups = useLookups();
  const [tab, setTab] = useState("people");
  const [company, setCompany] = useState<Company | null>(null);
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [people, setPeople] = useState<Member[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [mode, setMode] = useState<"" | "page" | "matching" | "ids">("");
  const [picked, setPicked] = useState<number[]>([]);
  const [excluded, setExcluded] = useState<number[]>([]);
  const [selected, setSelected] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [regenerate, setRegenerate] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [followups, setFollowups] = useState<{ member_id: number; name: string; status: string; stage: number }[]>([]);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [tags, setTags] = useState<Tag[]>([]);
  const [tagId, setTagId] = useState("");
  const [currentPageSize, setCurrentPageSize] = useState(50);
  const [sort, setSort] = useState<SortField>("name");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const headerCheckboxRef = useRef<HTMLInputElement>(null);
  const [addQuery, setAddQuery] = useState("");
  const [statusValue, setStatusValue] = useState("connection_requested");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const selection = useCallback(() => ({
    mode: mode || "ids",
    person_ids: mode === "matching" ? [] : mode === "page" ? [] : picked,
    excluded_ids: excluded,
    page,
    page_size: currentPageSize,
    linkedin: filters.linkedin,
    q: filters.q || null,
    job_title: filters.job_title || null,
    country: filters.country || null,
    company: filters.company || null,
    industry_id: filters.industry_id ? Number(filters.industry_id) : null,
    tag_ids: filters.tag_id ? [Number(filters.tag_id)] : [],
    status: filters.status || null,
    contacted: filters.contacted || null,
    generated: filters.generated || null,
    include_unverified: filters.linkedin !== "verified",
    regenerate,
    kind: "outreach",
  }), [currentPageSize, excluded, filters, mode, page, picked, regenerate]);

  const pagePersonIds = useMemo(() => people.map((person) => person.person_id), [people]);

  const checked = useCallback(
    (personId: number) => (mode === "matching" ? !excluded.includes(personId) : picked.includes(personId)),
    [excluded, mode, picked]
  );

  const allPageChecked = useMemo(
    () => pagePersonIds.length > 0 && pagePersonIds.every((personId) => checked(personId)),
    [checked, pagePersonIds]
  );

  const somePageChecked = useMemo(
    () => pagePersonIds.some((personId) => checked(personId)) && !allPageChecked,
    [allPageChecked, checked, pagePersonIds]
  );

  useEffect(() => {
    const input = headerCheckboxRef.current;
    if (input) input.indeterminate = somePageChecked;
  }, [somePageChecked, people]);

  const loadPeople = useCallback(async () => {
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(currentPageSize),
      linkedin: filters.linkedin,
      sort: sort || "name",
      direction: direction,
    });
    for (const key of ["q", "job_title", "country", "company", "industry_id", "status", "contacted", "generated", "tag_id"] as const) {
      if (filters[key]) query.set(key, filters[key]);
    }
    const payload = await apiFetch<{ total: number; items: Member[] }>(`/api/v1/crm/outreach/companies/${id}/people?${query}`);
    setPeople(payload.items);
    setTotal(payload.total);
  }, [filters, id, page, currentPageSize, sort, direction]);

  const loadMeta = useCallback(async () => {
    try {
      setCompany(await apiFetch<Company>(`/api/v1/crm/outreach/companies/${id}`));
      const jobs = await apiFetch<Job[]>(`/api/v1/crm/outreach/companies/${id}/jobs`);
      setJob(jobs[0] || null);
      setStats(await apiFetch<Record<string, number>>(`/api/v1/crm/outreach/companies/${id}/stats`));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this outreach company");
    }
  }, [id]);

  const loadTab = useCallback(async () => {
    if (tab === "messages") {
      const payload = await apiFetch<{ items: Message[] }>(`/api/v1/crm/outreach/companies/${id}/messages`);
      setMessages(payload.items);
    }
    if (tab === "followups") {
      const payload = await apiFetch<{ items: { member_id: number; name: string; status: string; stage: number }[] }>(`/api/v1/crm/outreach/companies/${id}/followups`);
      setFollowups(payload.items);
    }
  }, [id, tab]);

  const refreshPeopleWorkspace = useCallback(async () => {
    await loadMeta();
    await loadPeople();
  }, [loadMeta, loadPeople]);

  useEffect(() => { void loadMeta(); }, [loadMeta]);
  useEffect(() => { void loadTab(); }, [loadTab]);
  useEffect(() => { void loadPeople().catch((err) => setError(err instanceof Error ? err.message : "Could not load people")); }, [loadPeople]);

  const jobBusy = job && ["pending", "queued", "running"].includes(job.status);
  useEffect(() => {
    if (!jobBusy) return;
    const timer = window.setInterval(() => { void refreshPeopleWorkspace(); }, 3000);
    return () => window.clearInterval(timer);
  }, [jobBusy, refreshPeopleWorkspace]);

  const prevJobStatus = useRef<string | null>(null);
  useEffect(() => {
    const status = job?.status ?? null;
    if (prevJobStatus.current && status && prevJobStatus.current !== status && ["completed", "failed"].includes(status)) {
      void refreshPeopleWorkspace();
      if (status === "failed" && job && job.failed > 0) {
        setError("Message generation finished with failures. Check the Message column for details.");
      } else if (status === "completed") {
        setSuccess("Message generation finished.");
      }
    }
    prevJobStatus.current = status;
  }, [job, refreshPeopleWorkspace]);
  useEffect(() => { void apiFetch<Tag[]>("/api/v1/crm/tags").then(setTags).catch(() => undefined); }, []);

  function changeFilters(next: Filters) {
    setFilters(next);
    setPage(1);
    setMode("");
    setPicked([]);
    setExcluded([]);
    setSelected(0);
    setNotice("Selection cleared because the filters changed.");
  }

  function selectionBody(
    nextMode: "page" | "matching" | "ids",
    ids: number[],
    nextExcluded: number[]
  ) {
    return {
      mode: nextMode,
      person_ids: nextMode === "matching" ? [] : ids,
      excluded_ids: nextExcluded,
      page,
      page_size: currentPageSize,
      linkedin: filters.linkedin,
      q: filters.q || null,
      job_title: filters.job_title || null,
      country: filters.country || null,
      company: filters.company || null,
      industry_id: filters.industry_id ? Number(filters.industry_id) : null,
      tag_ids: filters.tag_id ? [Number(filters.tag_id)] : [],
      status: filters.status || null,
      contacted: filters.contacted || null,
      generated: filters.generated || null,
      include_unverified: filters.linkedin !== "verified",
      regenerate,
      kind: "outreach",
    };
  }

  async function choose(nextMode: "" | "page" | "matching" | "ids", ids: number[] = picked, nextExcluded: number[] = excluded) {
    if (!nextMode) {
      setMode("");
      setPicked([]);
      setExcluded([]);
      setSelected(0);
      setNotice(null);
      return;
    }
    setMode(nextMode);
    setPicked(ids);
    setExcluded(nextExcluded);
    try {
      const summary = await apiFetch<{ selected: number }>(`/api/v1/crm/outreach/companies/${id}/selection`, {
        method: "POST",
        body: JSON.stringify(selectionBody(nextMode, ids, nextExcluded)),
      });
      setSelected(summary.selected);
      setNotice(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update selection");
    }
  }

  function toggleSort(field: SortField) {
    setDirection(sort === field && direction === "asc" ? "desc" : "asc");
    setSort(field);
    setPage(1);
    setMode("");
    setPicked([]);
    setExcluded([]);
    setSelected(0);
    setNotice("Selection cleared because sorting changed.");
  }

  function deselectAll() {
    void choose("", [], []);
  }

  function selectAllMatching() {
    void choose("matching", [], []);
  }

  function selectCurrentPage() {
    if (mode === "matching") {
      const nextExcluded = excluded.filter((personId) => !pagePersonIds.includes(personId));
      void choose("matching", [], nextExcluded);
      return;
    }
    const merged = [...new Set([...picked, ...pagePersonIds])];
    void choose("ids", merged, []);
  }

  function toggleHeaderSelection() {
    if (!pagePersonIds.length) return;
    if (mode === "matching") {
      if (allPageChecked) {
        const nextExcluded = [...new Set([...excluded, ...pagePersonIds])];
        void choose("matching", [], nextExcluded);
      } else {
        const nextExcluded = excluded.filter((personId) => !pagePersonIds.includes(personId));
        void choose("matching", [], nextExcluded);
      }
      return;
    }
    if (allPageChecked) {
      const next = picked.filter((personId) => !pagePersonIds.includes(personId));
      void choose(next.length ? "ids" : "", next, []);
      return;
    }
    const merged = [...new Set([...picked, ...pagePersonIds])];
    void choose("ids", merged, []);
  }

  function toggle(personId: number) {
    if (mode === "matching") {
      const next = excluded.includes(personId) ? excluded.filter((item) => item !== personId) : [...excluded, personId];
      void choose("matching", [], next);
      return;
    }
    const next = picked.includes(personId) ? picked.filter((item) => item !== personId) : [...picked, personId];
    void choose(next.length ? "ids" : "", next, []);
  }

  async function generate(kind = "outreach") {
    try {
      const created = await apiFetch<Job>(`/api/v1/crm/outreach/companies/${id}/generate`, {
        method: "POST",
        body: JSON.stringify({ ...selection(), kind }),
      });
      setJob(created);
      if (created.total === 0) {
        setSuccess(`${created.skipped} skipped. No new messages were queued.`);
      } else {
        setSuccess(`${created.total} messages queued. ${created.skipped} skipped.`);
      }
      await refreshPeopleWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start generation");
    }
  }

  async function regeneratePerson(personId: number) {
    try {
      const created = await apiFetch<Job>(`/api/v1/crm/outreach/companies/${id}/generate`, {
        method: "POST",
        body: JSON.stringify({
          mode: "ids",
          person_ids: [personId],
          regenerate: true,
          linkedin: "any",
          include_unverified: true,
          kind: "outreach",
        }),
      });
      setJob(created);
      setSuccess("Retry queued for this person.");
      await refreshPeopleWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not retry generation");
    }
  }

  async function retryFailedJob() {
    if (!job) return;
    try {
      const retried = await apiFetch<Job>(`/api/v1/crm/outreach/jobs/${job.id}/retry`, { method: "POST" });
      setJob(retried);
      setSuccess("Retrying failed messages.");
      await refreshPeopleWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not retry failed messages");
    }
  }

  async function addPeople(event: FormEvent) {
    event.preventDefault();
    await apiFetch(`/api/v1/crm/outreach/companies/${id}/people`, { method: "POST", body: JSON.stringify({ q: addQuery, linkedin: "verified" }) });
    setAddQuery("");
    setSuccess("Matching verified people were added.");
    await refreshPeopleWorkspace();
  }

  async function saveSettings(event: FormEvent) {
    event.preventDefault();
    if (!company) return;
    setCompany(await apiFetch<Company>(`/api/v1/crm/outreach/companies/${id}`, { method: "PATCH", body: JSON.stringify(company) }));
    setSuccess("Outreach instructions saved.");
  }

  async function copyMessage(body: string) {
    await navigator.clipboard.writeText(body);
    setSuccess("Message copied.");
  }

  async function openProfile(memberId: number, url: string | null) {
    let openUrl = url;
    try {
      const result = await apiFetch<{ linkedin_url: string | null; status: string }>(
        `/api/v1/crm/outreach/members/${memberId}/open-linkedin`,
        { method: "POST" }
      );
      openUrl = result.linkedin_url || url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record LinkedIn visit");
    }
    if (openUrl) window.open(openUrl, "_blank", "noopener,noreferrer");
    void refreshPeopleWorkspace();
  }

  function changePageSize(size: number) {
    setCurrentPageSize(size);
    setPage(1);
  }

  return (
    <div className="page page-wide">
      <header className="page-head">
        <h1>{company?.name || "Outreach company"}</h1>
        <p>{company?.description}</p>
      </header>
      <Banners error={error} success={success} />
      <div className="card stat-row">
        <span>People {stats.people || 0}</span>
        <span>Verified {stats.linkedin_verified || 0}</span>
        <span>Generated {stats.messages_generated || 0}</span>
        <span>Pending {stats.messages_pending || 0}</span>
        <span>Failed {stats.messages_failed || 0}</span>
        <span>Replies {stats.replies || 0}</span>
        <span>Interested {stats.interested || 0}</span>
      </div>
      {job && (
        <div className="card">
          Job {job.status}: {job.generated} generated, {job.failed} failed, {job.pending} pending, {job.skipped} skipped.
          {job.failed > 0 && (
            <button type="button" className="btn secondary btn-sm" onClick={() => void retryFailedJob()}>
              Retry failed
            </button>
          )}
        </div>
      )}
      <div className="toolbar">
        {["people", "messages", "followups", "settings"].map((item) => (
          <button key={item} className={tab === item ? "btn" : "btn secondary"} onClick={() => setTab(item)}>{item}</button>
        ))}
      </div>
      {notice && <p className="cell-sub">{notice}</p>}
      {tab === "people" && (
        <section className="stack">
          <form className="toolbar" onSubmit={addPeople}>
            <input value={addQuery} onChange={(event) => setAddQuery(event.target.value)} placeholder="Add verified people by name" required />
            <button className="btn secondary" type="submit">Add people</button>
          </form>
          <div className="toolbar">
            <select value={filters.linkedin} onChange={(event) => changeFilters({ ...filters, linkedin: event.target.value })}>
              <option value="verified">LinkedIn verified</option>
              <option value="unverified">LinkedIn not found / unverified</option>
              <option value="any">Any LinkedIn status</option>
            </select>
            <input value={filters.q} placeholder="Name" onChange={(event) => changeFilters({ ...filters, q: event.target.value })} />
            <input value={filters.job_title} placeholder="Job title" onChange={(event) => changeFilters({ ...filters, job_title: event.target.value })} />
            <input value={filters.country} placeholder="Country" onChange={(event) => changeFilters({ ...filters, country: event.target.value })} />
            <input value={filters.company} placeholder="Employer" onChange={(event) => changeFilters({ ...filters, company: event.target.value })} />
            <select value={filters.industry_id} onChange={(event) => changeFilters({ ...filters, industry_id: event.target.value })}>
              <option value="">Any industry</option>
              {lookups.industries.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <select value={filters.tag_id} onChange={(event) => changeFilters({ ...filters, tag_id: event.target.value })}>
              <option value="">Any tag</option>
              {tags.map((tag) => <option key={tag.id} value={tag.id}>{tag.name}</option>)}
            </select>
            <select value={filters.status} onChange={(event) => changeFilters({ ...filters, status: event.target.value })}>
              <option value="">Any status</option>
              {OUTREACH_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <select value={filters.contacted} onChange={(event) => changeFilters({ ...filters, contacted: event.target.value })}>
              <option value="">Contacted or not</option>
              <option value="not_contacted">Not contacted</option>
              <option value="contacted">Contacted</option>
            </select>
            <select value={filters.generated} onChange={(event) => changeFilters({ ...filters, generated: event.target.value })}>
              <option value="">Message status</option>
              <option value="generated">Message generated</option>
              <option value="missing">Message not generated</option>
            </select>
          </div>
          <div className="toolbar">
            <button type="button" className="btn secondary btn-sm" onClick={() => selectCurrentPage()}>Select page</button>
            <button type="button" className="btn secondary btn-sm" onClick={() => selectAllMatching()}>Select all matching</button>
            <button type="button" className="btn secondary btn-sm" onClick={() => deselectAll()} disabled={!selected}>Deselect all</button>
            <strong>Selected: {selected}</strong>
            {mode === "matching" && excluded.length > 0 ? (
              <span className="cell-sub">{excluded.length} excluded from matching</span>
            ) : null}
            <button className="btn" disabled={!selected} onClick={() => void generate("outreach")}>{outreachGenerateLabel(selected)}</button>
            <label className="cell-sub"><input type="checkbox" checked={regenerate} onChange={(event) => setRegenerate(event.target.checked)} /> Regenerate existing messages</label>
            <select value={statusValue} onChange={(event) => setStatusValue(event.target.value)}>
              {OUTREACH_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <button className="btn secondary btn-sm" disabled={!selected} onClick={() => void apiFetch(`/api/v1/crm/outreach/companies/${id}/bulk-status?status=${statusValue}`, { method: "POST", body: JSON.stringify(selection()) }).then(loadPeople)}>Change status</button>
            <select value={tagId} onChange={(event) => setTagId(event.target.value)}>
              <option value="">Add tag</option>
              {tags.map((tag) => <option key={tag.id} value={tag.id}>{tag.name}</option>)}
            </select>
            <button className="btn secondary btn-sm" disabled={!selected || !tagId} onClick={() => void apiFetch(`/api/v1/crm/outreach/companies/${id}/tags?tag_id=${tagId}`, { method: "POST", body: JSON.stringify(selection()) })}>Add tags</button>
            <button className="btn secondary btn-sm" disabled={!selected} onClick={() => void apiFetch(`/api/v1/crm/outreach/companies/${id}/remove`, { method: "POST", body: JSON.stringify(selection()) }).then(loadPeople)}>Remove</button>
          </div>
          <p className="cell-sub">
            {total} {total === 1 ? "person matches" : "people match"} the current filters · page {page} of {Math.max(1, Math.ceil(total / currentPageSize))}
          </p>
          <div className="table-wrap panel">
            <table className="data-table">
              <thead>
                <tr>
                  <th>
                    <input
                      ref={headerCheckboxRef}
                      type="checkbox"
                      aria-label="Select all on this page"
                      checked={allPageChecked}
                      onChange={() => toggleHeaderSelection()}
                    />
                  </th>
                  <th><SortLabel field="name" label="Name" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="position" label="Position" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="employer" label="Employer" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="country" label="Country" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="linkedin" label="LinkedIn" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="verified" label="Verified" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="status" label="Status" sort={sort} direction={direction} onSort={toggleSort} /></th>
                  <th><SortLabel field="message" label="Message" sort={sort} direction={direction} onSort={toggleSort} /></th>
                </tr>
              </thead>
              <tbody>
                {people.map((person) => (
                  <tr key={person.id}>
                    <td><input type="checkbox" checked={checked(person.person_id)} onChange={() => toggle(person.person_id)} /></td>
                    <td>{person.name}</td>
                    <td>{person.job_title}</td>
                    <td>{person.employer}</td>
                    <td>{person.country}</td>
                    <td>
                      {person.linkedin_url ? (
                        <button type="button" className="btn secondary btn-sm" onClick={() => void openProfile(person.id, person.linkedin_url)}>
                          Open profile
                        </button>
                      ) : (
                        "Not found"
                      )}
                    </td>
                    <td>{person.linkedin_verified ? "Verified" : "Unverified"}</td>
                    <td>
                      <select value={person.status} onChange={(event) => void apiFetch(`/api/v1/crm/outreach/members/${person.id}/status`, { method: "POST", body: JSON.stringify({ status: event.target.value }) }).then(loadPeople)}>
                        {OUTREACH_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </select>
                    </td>
                    <td>
                      <MessageCell person={person} onRetry={regeneratePerson} />
                    </td>
                  </tr>
                ))}
                {!people.length && <tr><td colSpan={9} className="empty">No people match these filters. Verified LinkedIn profiles are shown by default.</td></tr>}
              </tbody>
            </table>
          </div>
          <Pager
            page={page}
            pageSize={currentPageSize}
            total={total}
            onPage={setPage}
            pageSizes={[...PAGE_SIZE_OPTIONS]}
            onPageSize={changePageSize}
          />
        </section>
      )}
      {tab === "messages" && (
        <section className="stack">
          <a className="btn secondary btn-sm" href={`/api/v1/crm/outreach/companies/${id}/messages.csv`}>Export</a>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Person</th><th>Employer</th><th>Message</th><th>Status</th><th>Generated</th><th /></tr></thead>
              <tbody>
                {messages.map((message) => (
                  <tr key={message.id}>
                    <td>{message.name}<div className="cell-sub">{message.job_title}</div></td>
                    <td>{message.employer}</td>
                    <td>
                      <textarea rows={4} value={drafts[message.id] ?? message.body} onChange={(event) => setDrafts({ ...drafts, [message.id]: event.target.value })} />
                    </td>
                    <td>
                      <select value={message.status} onChange={(event) => void apiFetch(`/api/v1/crm/outreach/members/${message.member_id}/status`, { method: "POST", body: JSON.stringify({ status: event.target.value }) }).then(loadTab)}>
                        {OUTREACH_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </select>
                    </td>
                    <td>{message.created_at.slice(0, 16)} v{message.version}</td>
                    <td className="stack">
                      <button className="btn btn-sm" onClick={() => void copyMessage(drafts[message.id] ?? message.body)}>Copy Message</button>
                      <button className="btn secondary btn-sm" onClick={() => void openProfile(message.member_id, message.linkedin_url)}>Open LinkedIn</button>
                      <button className="btn secondary btn-sm" onClick={() => void apiFetch(`/api/v1/crm/outreach/messages/${message.id}`, { method: "PATCH", body: JSON.stringify({ body: drafts[message.id] ?? message.body }) }).then(loadTab)}>Edit Message</button>
                      <button className="btn secondary btn-sm" onClick={() => void regeneratePerson(message.person_id)}>Regenerate</button>
                    </td>
                  </tr>
                ))}
                {!messages.length && <tr><td colSpan={6} className="empty">Generated messages stay here after you leave this page.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {tab === "followups" && (
        <section className="stack">
          <button className="btn" onClick={() => void apiFetch<Job>(`/api/v1/crm/outreach/companies/${id}/generate`, { method: "POST", body: JSON.stringify({ mode: "matching", kind: "followup", linkedin: "verified", regenerate: false }) }).then((created) => { setJob(created); setSuccess(`${created.total} follow-ups queued.`); })}>Generate follow-ups for people who are due</button>
          {followups.map((item) => <div key={item.member_id} className="card">{item.name} · stage {item.stage} · {item.status}</div>)}
          {!followups.length && <p className="empty">Nobody is due for a follow-up. Replied, not interested, and do-not-contact people are excluded.</p>}
        </section>
      )}
      {tab === "settings" && company && (
        <form className="card stack" onSubmit={saveSettings}>
          <label>Description<textarea rows={4} value={company.description || ""} onChange={(event) => setCompany({ ...company, description: event.target.value })} /></label>
          <label>Outreach instructions<textarea rows={10} value={company.outreach_instructions || ""} onChange={(event) => setCompany({ ...company, outreach_instructions: event.target.value })} /></label>
          <label>Follow-up instructions<textarea rows={6} value={company.followup_instructions || ""} onChange={(event) => setCompany({ ...company, followup_instructions: event.target.value })} /></label>
          <label><input type="checkbox" checked={company.followup_enabled} onChange={(event) => setCompany({ ...company, followup_enabled: event.target.checked })} /> Enable follow-up tracking</label>
          <label>Stages<input type="number" min={1} max={2} value={company.followup_stages} onChange={(event) => setCompany({ ...company, followup_stages: Number(event.target.value) })} /></label>
          <label>Days between follow-ups<input value={company.followup_days.join(", ")} onChange={(event) => setCompany({ ...company, followup_days: event.target.value.split(",").map((item) => Number(item.trim())).filter((item) => item > 0) })} /></label>
          <label><input type="checkbox" checked={company.mark_open_as_reached} onChange={(event) => setCompany({ ...company, mark_open_as_reached: event.target.checked })} /> Mark as reached out when opening a LinkedIn profile</label>
          <p className="cell-sub">Opening a profile records a connection request. It does not mark a message as sent.</p>
          <button className="btn" type="submit">Save instructions</button>
        </form>
      )}
    </div>
  );
}
