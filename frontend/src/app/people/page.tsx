"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { TagBadge, TagFilter } from "@/components/crm/tags";
import { PersonExtras, PersonIdentity } from "@/components/crm/forms";
import { Banners, Modal, Pager, StatusBadge } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { CompanyListItem, Page, PersonListItem, crmPath, downloadCsv, importCsv } from "@/lib/crm";
import { PersonFormState, emptyPersonForm, parseTagQuery, personPayload, toQuery } from "@/lib/crm-logic";

export default function PeoplePage() {
  const searchParams = useSearchParams();
  const tagState = parseTagQuery(searchParams.toString());
  const [search, setSearch] = useState("");
  const [country, setCountry] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [companies, setCompanies] = useState<CompanyListItem[]>([]);
  const [sort, setSort] = useState("full_name");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<PersonListItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<PersonFormState>(emptyPersonForm());
  const [pendingDelete, setPendingDelete] = useState<PersonListItem | null>(null);
  const tagKey = `${tagState.ids.join(",")}|${tagState.match}`;
  const seenTagKey = useRef(tagKey);

  useEffect(() => {
    apiFetch<Page<CompanyListItem>>("/api/v1/crm/companies?page_size=100&sort=name")
      .then((pageData) => setCompanies(pageData.items))
      .catch(() => setCompanies([]));
  }, []);

  const load = useCallback(async () => {
    const tagsChanged = seenTagKey.current !== tagKey;
    if (tagsChanged) seenTagKey.current = tagKey;
    const requestPage = tagsChanged ? 1 : page;
    if (tagsChanged && page !== 1) setPage(1);
    setLoading(true);
    setError(null);
    try {
      const query = new URLSearchParams(toQuery({ page: requestPage, page_size: 20, search, country, job_title: jobTitle, company_id: companyId, sort, direction, tag_match: tagState.match }));
      tagState.ids.forEach((id) => query.append("tag_id", id));
      setData(await apiFetch<Page<PersonListItem>>(`/api/v1/crm/people?${query.toString()}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load people");
    } finally {
      setLoading(false);
    }
  }, [page, search, country, jobTitle, companyId, sort, direction, tagKey]);

  useEffect(() => {
    load();
  }, [load]);

  function toggleSort(field: string) {
    setDirection(sort === field && direction === "asc" ? "desc" : "asc");
    setSort(field);
    setPage(1);
  }

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    const payload = personPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      await apiFetch("/api/v1/crm/people", { method: "POST", body: JSON.stringify(payload.body) });
      setFormOpen(false);
      setForm(emptyPersonForm());
      setSuccess("Person created.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create person");
    }
  }

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <h1 className="page-title">People</h1>
          <p className="page-subtitle">One record per person, even when they work with several companies or projects.</p>
        </div>
        <div className="row-actions">
          <button type="button" className="btn" onClick={() => setFormOpen(true)}>New person</button>
          <button type="button" className="btn secondary" onClick={() => downloadCsv(crmPath("/api/v1/crm/people/export/csv", { search, country, job_title: jobTitle, company_id: companyId, sort, direction }), "people.csv").catch((err: unknown) => setError(err instanceof Error ? err.message : "Export failed"))}>Export CSV</button>
          <label className="btn secondary file-btn">
            Import CSV
            <input type="file" accept=".csv,text/csv" hidden onChange={(event) => {
              const file = event.target.files?.[0];
              if (!file) return;
              importCsv("/api/v1/crm/people/import/csv", file)
                .then((result) => {
                  setSuccess(`Imported ${result.created} people. Skipped ${result.skipped}.`);
                  if (result.errors[0]) setError(`Row ${result.errors[0].row}: ${result.errors[0].message}`);
                  return load();
                })
                .catch((err: unknown) => setError(err instanceof Error ? err.message : "Import failed"));
              event.target.value = "";
            }} />
          </label>
        </div>
      </div>
      <Banners error={error} success={success} />
      <div className="toolbar">
        <input className="grow" placeholder="Search name, title, email, or LinkedIn" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <input placeholder="Country" value={country} onChange={(event) => { setCountry(event.target.value); setPage(1); }} />
        <input placeholder="Job title" value={jobTitle} onChange={(event) => { setJobTitle(event.target.value); setPage(1); }} />
        <TagFilter />
        <select value={companyId} onChange={(event) => { setCompanyId(event.target.value); setPage(1); }}>
          <option value="">All companies</option>
          {companies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </div>
      {loading ? <p className="empty">Loading people…</p> : null}
      {!loading && data && data.items.length === 0 ? <p className="empty">No people match these filters.</p> : null}
      {data && data.items.length > 0 ? (
        <div className="table-wrap panel">
          <table className="data-table">
            <thead>
              <tr>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("full_name")}>Name</button></th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("job_title")}>Title</button></th>
                <th>Email</th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("country")}>Country</button></th>
                <th>Companies</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((person) => (
                <tr key={person.id}>
                  <td><Link href={`/people/${person.id}`}>{person.full_name}</Link><div className="tag-row">{(person.tags || []).map((tag) => <TagBadge key={tag.id} tag={tag} />)}</div></td>
                  <td>{person.job_title || "—"}</td>
                  <td>{person.primary_email || "—"}{person.primary_email ? <div className="cell-sub">{person.primary_email_status.replace(/_/g, " ")}</div> : null}</td>
                  <td>{person.country || "—"}</td>
                  <td>{person.companies.map((company) => company.name).join(", ") || "—"}</td>
                  <td><StatusBadge status={person.data_status} /> <button type="button" className="btn danger btn-sm" onClick={() => setPendingDelete(person)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
        </div>
      ) : null}
      {formOpen ? (
        <Modal title="New person" onClose={() => setFormOpen(false)}>
          <form onSubmit={onCreate}>
            <PersonIdentity form={form} onChange={setForm} />
            <PersonExtras form={form} onChange={setForm} />
            <button type="submit" className="btn">Create person</button>
          </form>
        </Modal>
      ) : null}
      {pendingDelete ? (
        <Modal title="Delete person" onClose={() => setPendingDelete(null)}>
          <p>Delete {pendingDelete.full_name}? Companies and projects stay in the CRM.</p>
          <button type="button" className="btn danger" onClick={async () => {
            await apiFetch(`/api/v1/crm/people/${pendingDelete.id}`, { method: "DELETE" });
            setPendingDelete(null);
            setSuccess("Person deleted.");
            await load();
          }}>Delete person</button>
        </Modal>
      ) : null}
    </div>
  );
}
