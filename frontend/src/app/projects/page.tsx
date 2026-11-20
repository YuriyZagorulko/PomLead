"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { TagBadge, TagFilter } from "@/components/crm/tags";
import { ProjectExtras, ProjectIdentity } from "@/components/crm/forms";
import { Banners, IdentificationBadge, Modal, Pager, StatusBadge } from "@/components/crm/ui";
import { useLookups } from "@/components/crm/useLookups";
import { apiFetch } from "@/lib/api";
import { CompanyListItem, Page, ProjectListItem, crmPath, downloadCsv, importCsv } from "@/lib/crm";
import { IDENTIFICATION_OPTIONS, ProjectFormState, emptyProjectForm, parseTagQuery, projectPayload, toQuery } from "@/lib/crm-logic";

export default function ProjectsPage() {
  const lookups = useLookups();
  const searchParams = useSearchParams();
  const tagState = parseTagQuery(searchParams.toString());
  const [search, setSearch] = useState("");
  const [typeId, setTypeId] = useState("");
  const [industryId, setIndustryId] = useState("");
  const [statusId, setStatusId] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [identification, setIdentification] = useState("");
  const [companies, setCompanies] = useState<CompanyListItem[]>([]);
  const [sort, setSort] = useState("name");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<ProjectListItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<ProjectFormState>(emptyProjectForm());
  const [pendingDelete, setPendingDelete] = useState<ProjectListItem | null>(null);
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
      const query = new URLSearchParams(toQuery({ page: requestPage, page_size: 20, search, project_type_id: typeId, industry_id: industryId, status_id: statusId, company_id: companyId, identification_status: identification, sort, direction, tag_match: tagState.match }));
      tagState.ids.forEach((id) => query.append("tag_id", id));
      setData(await apiFetch<Page<ProjectListItem>>(`/api/v1/crm/projects?${query.toString()}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load projects");
    } finally {
      setLoading(false);
    }
  }, [page, search, typeId, industryId, statusId, companyId, identification, sort, direction, tagKey]);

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
    const payload = projectPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      await apiFetch("/api/v1/crm/projects", { method: "POST", body: JSON.stringify(payload.body) });
      setFormOpen(false);
      setForm(emptyProjectForm());
      setSuccess("Project created.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create project");
    }
  }

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <h1 className="page-title">Projects</h1>
          <p className="page-subtitle">Products and initiatives. A project can belong to several companies and people.</p>
        </div>
        <div className="row-actions">
          <button type="button" className="btn" onClick={() => setFormOpen(true)}>New project</button>
          <button type="button" className="btn secondary" onClick={() => downloadCsv(crmPath("/api/v1/crm/projects/export/csv", { search, project_type_id: typeId, industry_id: industryId, status_id: statusId, company_id: companyId, sort, direction }), "projects.csv").catch((err: unknown) => setError(err instanceof Error ? err.message : "Export failed"))}>Export CSV</button>
          <label className="btn secondary file-btn">
            Import CSV
            <input type="file" accept=".csv,text/csv" hidden onChange={(event) => {
              const file = event.target.files?.[0];
              if (!file) return;
              importCsv("/api/v1/crm/projects/import/csv", file)
                .then((result) => {
                  setSuccess(`Imported ${result.created} projects. Skipped ${result.skipped}.`);
                  if (result.errors[0]) setError(`Row ${result.errors[0].row}: ${result.errors[0].message}`);
                  return load();
                })
                .catch((err: unknown) => setError(err instanceof Error ? err.message : "Import failed"));
              event.target.value = "";
            }} />
          </label>
        </div>
      </div>
      <Banners error={error || lookups.error} success={success} />
      <div className="toolbar">
        <TagFilter />
        <input className="grow" placeholder="Search projects" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <select value={typeId} onChange={(event) => { setTypeId(event.target.value); setPage(1); }}>
          <option value="">All types</option>
          {lookups.projectTypes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <select value={industryId} onChange={(event) => { setIndustryId(event.target.value); setPage(1); }}>
          <option value="">All industries</option>
          {lookups.industries.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <select value={statusId} onChange={(event) => { setStatusId(event.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {lookups.projectStatuses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <select value={identification} onChange={(event) => { setIdentification(event.target.value); setPage(1); }}>
          <option value="">All identification</option>
          {IDENTIFICATION_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
        <select value={companyId} onChange={(event) => { setCompanyId(event.target.value); setPage(1); }}>
          <option value="">All companies</option>
          {companies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </div>
      {loading ? <p className="empty">Loading projects…</p> : null}
      {!loading && data && data.items.length === 0 ? <p className="empty">No projects match these filters.</p> : null}
      {data && data.items.length > 0 ? (
        <div className="table-wrap panel">
          <table className="data-table">
            <thead>
              <tr>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("name")}>Name</button></th>
                <th>Type</th>
                <th>Industry</th>
                <th>Status</th>
                <th>Companies</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((project) => (
                <tr key={project.id}>
                  <td><Link href={`/projects/${project.id}`}>{project.name}</Link><div className="tag-row">{(project.tags || []).map((tag) => <TagBadge key={tag.id} tag={tag} />)}</div></td>
                  <td>{project.project_type?.name || "—"}</td>
                  <td>{project.industry?.name || "—"}</td>
                  <td>{project.status?.name || "—"}</td>
                  <td>{project.companies.map((company) => company.name).join(", ") || "—"}</td>
                  <td><StatusBadge status={project.data_status} /> <IdentificationBadge status={project.identification_status} /> <button type="button" className="btn danger btn-sm" onClick={() => setPendingDelete(project)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
        </div>
      ) : null}
      {formOpen ? (
        <Modal title="New project" onClose={() => setFormOpen(false)}>
          <form onSubmit={onCreate}>
            <ProjectIdentity form={form} onChange={setForm} projectTypes={lookups.projectTypes} industries={lookups.industries} statuses={lookups.projectStatuses} />
            <ProjectExtras form={form} onChange={setForm} />
            <button type="submit" className="btn">Create project</button>
          </form>
        </Modal>
      ) : null}
      {pendingDelete ? (
        <Modal title="Delete project" onClose={() => setPendingDelete(null)}>
          <p>Delete {pendingDelete.name}? Companies and people stay in the CRM.</p>
          <button type="button" className="btn danger" onClick={async () => {
            await apiFetch(`/api/v1/crm/projects/${pendingDelete.id}`, { method: "DELETE" });
            setPendingDelete(null);
            setSuccess("Project deleted.");
            await load();
          }}>Delete project</button>
        </Modal>
      ) : null}
    </div>
  );
}
