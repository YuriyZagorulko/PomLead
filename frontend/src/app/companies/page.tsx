"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { TagBadge, TagFilter } from "@/components/crm/tags";
import { CompanyExtras, CompanyIdentity } from "@/components/crm/forms";
import { Banners, IdentificationBadge, Modal, Pager, StatusBadge } from "@/components/crm/ui";
import { useLookups } from "@/components/crm/useLookups";
import { apiFetch } from "@/lib/api";
import { CompanyListItem, ImportResult, Page, crmPath, downloadCsv, importCsv } from "@/lib/crm";
import { CompanyFormState, IDENTIFICATION_OPTIONS, companyPayload, emptyCompanyForm, parseTagQuery, toQuery } from "@/lib/crm-logic";

export default function CompaniesPage() {
  const lookups = useLookups();
  const searchParams = useSearchParams();
  const tagState = parseTagQuery(searchParams.toString());
  const [search, setSearch] = useState("");
  const [country, setCountry] = useState("");
  const [industryId, setIndustryId] = useState("");
  const [typeId, setTypeId] = useState("");
  const [identification, setIdentification] = useState("");
  const [sort, setSort] = useState("name");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<CompanyListItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<CompanyFormState>(emptyCompanyForm());
  const [pendingDelete, setPendingDelete] = useState<CompanyListItem | null>(null);
  const tagKey = `${tagState.ids.join(",")}|${tagState.match}`;
  const seenTagKey = useRef(tagKey);

  const load = useCallback(async () => {
    const tagsChanged = seenTagKey.current !== tagKey;
    if (tagsChanged) seenTagKey.current = tagKey;
    const requestPage = tagsChanged ? 1 : page;
    if (tagsChanged && page !== 1) setPage(1);
    setLoading(true);
    setError(null);
    try {
      const query = new URLSearchParams(toQuery({
        page: requestPage,
        page_size: 20,
        search,
        country,
        industry_id: industryId,
        company_type_id: typeId,
        identification_status: identification,
        sort,
        direction,
        tag_match: tagState.match,
      }));
      tagState.ids.forEach((id) => query.append("tag_id", id));
      setData(await apiFetch<Page<CompanyListItem>>(`/api/v1/crm/companies?${query.toString()}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load companies");
    } finally {
      setLoading(false);
    }
  }, [page, search, country, industryId, typeId, identification, sort, direction, tagKey]);

  useEffect(() => {
    load();
  }, [load]);

  function toggleSort(field: string) {
    if (sort === field) {
      setDirection((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSort(field);
      setDirection("asc");
    }
    setPage(1);
  }

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    const payload = companyPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      await apiFetch("/api/v1/crm/companies", { method: "POST", body: JSON.stringify(payload.body) });
      setFormOpen(false);
      setForm(emptyCompanyForm());
      setSuccess("Company created.");
      setPage(1);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create company");
    }
  }

  async function onDelete() {
    if (!pendingDelete) return;
    try {
      await apiFetch(`/api/v1/crm/companies/${pendingDelete.id}`, { method: "DELETE" });
      setPendingDelete(null);
      setSuccess("Company deleted.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete company");
    }
  }

  async function onImport(file: File) {
    try {
      const result: ImportResult = await importCsv("/api/v1/crm/companies/import/csv", file);
      setSuccess(`Imported ${result.created} companies. Skipped ${result.skipped}.`);
      if (result.errors[0]) setError(`Row ${result.errors[0].row}: ${result.errors[0].message}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <h1 className="page-title">Companies</h1>
          <p className="page-subtitle">Organizations in the CRM. People and projects stay linked here without being copied.</p>
        </div>
        <div className="row-actions">
          <button type="button" className="btn" onClick={() => setFormOpen(true)}>
            New company
          </button>
          <button
            type="button"
            className="btn secondary"
            onClick={() =>
              downloadCsv(crmPath("/api/v1/crm/companies/export/csv", { search, country, industry_id: industryId, company_type_id: typeId, sort, direction }), "companies.csv").catch((err: unknown) =>
                setError(err instanceof Error ? err.message : "Export failed"),
              )
            }
          >
            Export CSV
          </button>
          <label className="btn secondary file-btn">
            Import CSV
            <input
              type="file"
              accept=".csv,text/csv"
              hidden
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) onImport(file);
                event.target.value = "";
              }}
            />
          </label>
        </div>
      </div>
      <Banners error={error || lookups.error} success={success} />
      <div className="toolbar">
        <input className="grow" placeholder="Search by name" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <input placeholder="Country" value={country} onChange={(event) => { setCountry(event.target.value); setPage(1); }} />
        <select value={industryId} onChange={(event) => { setIndustryId(event.target.value); setPage(1); }}>
          <option value="">All industries</option>
          {lookups.industries.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <select value={identification} onChange={(event) => { setIdentification(event.target.value); setPage(1); }}>
          <option value="">All identification</option>
          {IDENTIFICATION_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
        <TagFilter />
        <select value={typeId} onChange={(event) => { setTypeId(event.target.value); setPage(1); }}>
          <option value="">All company types</option>
          {lookups.companyTypes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </div>
      {loading ? <p className="empty">Loading companies…</p> : null}
      {!loading && data && data.items.length === 0 ? <p className="empty">No companies match these filters.</p> : null}
      {data && data.items.length > 0 ? (
        <div className="table-wrap panel">
          <table className="data-table">
            <thead>
              <tr>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("name")}>Name</button></th>
                <th>Type</th>
                <th>Industry</th>
                <th><button type="button" className="th-sort" onClick={() => toggleSort("country")}>Country</button></th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((company) => (
                <tr key={company.id}>
                  <td><Link href={`/companies/${company.id}`}>{company.name}</Link><div className="cell-sub">{company.website || company.city || ""}</div><div className="tag-row">{(company.tags || []).map((tag) => <TagBadge key={tag.id} tag={tag} />)}</div></td>
                  <td>{company.company_type?.name || "—"}</td>
                  <td>{company.industry?.name || "—"}</td>
                  <td>{company.country || "—"}</td>
                  <td><StatusBadge status={company.data_status} /> <IdentificationBadge status={company.identification_status} /></td>
                  <td><button type="button" className="btn danger btn-sm" onClick={() => setPendingDelete(company)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
        </div>
      ) : null}
      {formOpen ? (
        <Modal title="New company" onClose={() => setFormOpen(false)}>
          <form onSubmit={onCreate}>
            <CompanyIdentity form={form} onChange={setForm} companyTypes={lookups.companyTypes} industries={lookups.industries} />
            <CompanyExtras form={form} onChange={setForm} />
            <button type="submit" className="btn">Create company</button>
          </form>
        </Modal>
      ) : null}
      {pendingDelete ? (
        <Modal title="Delete company" onClose={() => setPendingDelete(null)}>
          <p>Delete {pendingDelete.name}? Linked people and projects stay in the CRM. Only this company and its relationships are removed.</p>
          <div className="row-actions">
            <button type="button" className="btn danger" onClick={onDelete}>Delete company</button>
            <button type="button" className="btn secondary" onClick={() => setPendingDelete(null)}>Cancel</button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
