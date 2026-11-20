"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { EnrichmentPanel } from "@/components/crm/EnrichmentPanel";
import { TagSelector } from "@/components/crm/tags";
import { PersonExtras, PersonIdentity } from "@/components/crm/forms";
import { Banners, Modal, StatusBadge } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { CompanyListItem, Page, PersonDetail, ProjectListItem } from "@/lib/crm";
import { PersonFormState, personPayload, personToForm, toQuery } from "@/lib/crm-logic";

export default function PersonDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [person, setPerson] = useState<PersonDetail | null>(null);
  const [form, setForm] = useState<PersonFormState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [companyQuery, setCompanyQuery] = useState("");
  const [companyHits, setCompanyHits] = useState<CompanyListItem[]>([]);
  const [companyId, setCompanyId] = useState<number | "">("");
  const [jobTitle, setJobTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [relationshipType, setRelationshipType] = useState("");
  const [newCompany, setNewCompany] = useState(false);
  const [companyName, setCompanyName] = useState("");
  const [projectQuery, setProjectQuery] = useState("");
  const [projectHits, setProjectHits] = useState<ProjectListItem[]>([]);
  const [projectId, setProjectId] = useState<number | "">("");
  const [role, setRole] = useState("");
  const [newProject, setNewProject] = useState(false);
  const [projectName, setProjectName] = useState("");

  async function load() {
    setLoading(true);
    try {
      const next = await apiFetch<PersonDetail>(`/api/v1/crm/people/${params.id}`);
      setPerson(next);
      setForm(personToForm(next));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load person");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [params.id]);

  useEffect(() => {
    if (companyQuery.trim().length < 1) return setCompanyHits([]);
    const handle = setTimeout(() => {
      apiFetch<Page<CompanyListItem>>(`/api/v1/crm/companies?${toQuery({ search: companyQuery, page_size: 8 })}`).then((page) => setCompanyHits(page.items)).catch(() => setCompanyHits([]));
    }, 250);
    return () => clearTimeout(handle);
  }, [companyQuery]);

  useEffect(() => {
    if (projectQuery.trim().length < 1) return setProjectHits([]);
    const handle = setTimeout(() => {
      apiFetch<Page<ProjectListItem>>(`/api/v1/crm/projects?${toQuery({ search: projectQuery, page_size: 8 })}`).then((page) => setProjectHits(page.items)).catch(() => setProjectHits([]));
    }, 250);
    return () => clearTimeout(handle);
  }, [projectQuery]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const payload = personPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      const next = await apiFetch<PersonDetail>(`/api/v1/crm/people/${params.id}`, { method: "PATCH", body: JSON.stringify(payload.body) });
      setPerson(next);
      setForm(personToForm(next));
      setSuccess("Person saved.");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save person");
    }
  }

  if (loading) return <p className="empty">Loading person…</p>;
  if (!person || !form) return <div className="error-banner">{error || "Person not found"}</div>;

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <p className="crumb"><Link href="/people">People</Link></p>
          <h1 className="page-title">{person.full_name}</h1>
          <TagSelector kind="people" id={person.id} tags={person.tags || []} onChange={() => void load()} />
          <StatusBadge status={person.data_status} />
        </div>
        <div className="row-actions">
          <button type="submit" form="person-form" className="btn">Save</button>
          <button type="button" className="btn danger" onClick={() => setConfirmDelete(true)}>Delete</button>
        </div>
      </div>
      <Banners error={error} success={success} />
      <form id="person-form" onSubmit={onSave}>
        <PersonIdentity form={form} onChange={setForm} />
      </form>
      <section className="card" id="companies">
        <h2>Companies</h2>
        {person.company_links.length === 0 ? <p className="empty">No companies linked yet.</p> : null}
        {person.company_links.map((link) => (
          <div className="link-row" key={link.id}>
            <div>
              <Link href={`/companies/${link.company.id}`}>{link.company.name}</Link>
              <div className="cell-sub">{[link.job_title, link.department, link.relationship_type].filter(Boolean).join(" · ") || "Linked"}</div>
            </div>
            <button type="button" className="btn secondary btn-sm" onClick={async () => {
              await apiFetch(`/api/v1/crm/people/${person.id}/companies/${link.id}`, { method: "DELETE" });
              setSuccess("Relationship removed. The company is still in the CRM.");
              await load();
            }}>Remove link</button>
          </div>
        ))}
        <form className="stack" onSubmit={async (event) => {
          event.preventDefault();
          const body = newCompany
            ? { company: { name: companyName }, job_title: jobTitle || null, department: department || null, relationship_type: relationshipType || null }
            : { company_id: companyId, job_title: jobTitle || null, department: department || null, relationship_type: relationshipType || null };
          if (!newCompany && !companyId) return setError("Choose a company or create one.");
          try {
            await apiFetch(`/api/v1/crm/people/${person.id}/companies`, { method: "POST", body: JSON.stringify(body) });
            setSuccess("Company linked.");
            setCompanyId("");
            setCompanyName("");
            setJobTitle("");
            await load();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not link company");
          }
        }}>
          <label className="check-row"><input type="checkbox" checked={newCompany} onChange={(event) => setNewCompany(event.target.checked)} /> Create a new company</label>
          {newCompany ? <input placeholder="Company name" value={companyName} onChange={(event) => setCompanyName(event.target.value)} /> : (
            <>
              <input placeholder="Search companies" value={companyQuery} onChange={(event) => setCompanyQuery(event.target.value)} />
              <div className="search-results">{companyHits.map((hit) => <button type="button" key={hit.id} className={companyId === hit.id ? "active" : ""} onClick={() => setCompanyId(hit.id)}>{hit.name}</button>)}</div>
            </>
          )}
          <div className="form-grid">
            <input placeholder="Job title" value={jobTitle} onChange={(event) => setJobTitle(event.target.value)} />
            <input placeholder="Department" value={department} onChange={(event) => setDepartment(event.target.value)} />
            <input placeholder="Relationship type" value={relationshipType} onChange={(event) => setRelationshipType(event.target.value)} />
          </div>
          <button type="submit" className="btn btn-sm">Link company</button>
        </form>
      </section>
      <section className="card" id="projects">
        <h2>Projects</h2>
        {person.projects.length === 0 ? <p className="empty">No projects linked yet.</p> : null}
        {person.projects.map((link) => (
          <div className="link-row" key={link.id}>
            <div><Link href={`/projects/${link.project.id}`}>{link.project.name}</Link><div className="cell-sub">{link.role || "Participant"}</div></div>
            <button type="button" className="btn secondary btn-sm" onClick={async () => {
              await apiFetch(`/api/v1/crm/people/${person.id}/projects/${link.id}`, { method: "DELETE" });
              setSuccess("Relationship removed. The project is still in the CRM.");
              await load();
            }}>Remove link</button>
          </div>
        ))}
        <form className="stack" onSubmit={async (event) => {
          event.preventDefault();
          const body = newProject ? { project: { name: projectName }, role: role || null } : { project_id: projectId, role: role || null };
          if (!newProject && !projectId) return setError("Choose a project or create one.");
          try {
            await apiFetch(`/api/v1/crm/people/${person.id}/projects`, { method: "POST", body: JSON.stringify(body) });
            setSuccess("Project linked.");
            setProjectId("");
            setProjectName("");
            setRole("");
            await load();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not link project");
          }
        }}>
          <label className="check-row"><input type="checkbox" checked={newProject} onChange={(event) => setNewProject(event.target.checked)} /> Create a new project</label>
          {newProject ? <input placeholder="Project name" value={projectName} onChange={(event) => setProjectName(event.target.value)} /> : (
            <>
              <input placeholder="Search projects" value={projectQuery} onChange={(event) => setProjectQuery(event.target.value)} />
              <div className="search-results">{projectHits.map((hit) => <button type="button" key={hit.id} className={projectId === hit.id ? "active" : ""} onClick={() => setProjectId(hit.id)}>{hit.name}</button>)}</div>
            </>
          )}
          <input placeholder="Role" value={role} onChange={(event) => setRole(event.target.value)} />
          <button type="submit" className="btn btn-sm">Link project</button>
        </form>
      </section>
      <EnrichmentPanel kind="person" id={person.id} />
      <form onSubmit={onSave}>
        <PersonExtras form={form} onChange={setForm} />
        <button type="submit" className="btn">Save</button>
      </form>
      {confirmDelete ? (
        <Modal title="Delete person" onClose={() => setConfirmDelete(false)}>
          <p>Delete {person.full_name}? Companies and projects remain in the CRM.</p>
          <button type="button" className="btn danger" onClick={async () => {
            await apiFetch(`/api/v1/crm/people/${person.id}`, { method: "DELETE" });
            router.push("/people");
          }}>Delete person</button>
        </Modal>
      ) : null}
    </div>
  );
}
