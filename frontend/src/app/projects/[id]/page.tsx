"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { ProjectExtras, ProjectIdentity } from "@/components/crm/forms";
import { TagSelector } from "@/components/crm/tags";
import { Banners, IdentificationBadge, Modal, StatusBadge } from "@/components/crm/ui";
import { useLookups } from "@/components/crm/useLookups";
import { apiFetch } from "@/lib/api";
import { CompanyListItem, Page, PersonListItem, ProjectDetail } from "@/lib/crm";
import { ProjectFormState, projectPayload, projectToForm, toQuery } from "@/lib/crm-logic";

export default function ProjectDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const lookups = useLookups();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [form, setForm] = useState<ProjectFormState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [companyQuery, setCompanyQuery] = useState("");
  const [companyHits, setCompanyHits] = useState<CompanyListItem[]>([]);
  const [companyId, setCompanyId] = useState<number | "">("");
  const [companyRelation, setCompanyRelation] = useState("");
  const [newCompany, setNewCompany] = useState(false);
  const [companyName, setCompanyName] = useState("");
  const [personQuery, setPersonQuery] = useState("");
  const [personHits, setPersonHits] = useState<PersonListItem[]>([]);
  const [personId, setPersonId] = useState<number | "">("");
  const [role, setRole] = useState("");
  const [newPerson, setNewPerson] = useState(false);
  const [personName, setPersonName] = useState("");

  async function load() {
    setLoading(true);
    try {
      const next = await apiFetch<ProjectDetail>(`/api/v1/crm/projects/${params.id}`);
      setProject(next);
      setForm(projectToForm(next));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load project");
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
    if (personQuery.trim().length < 1) return setPersonHits([]);
    const handle = setTimeout(() => {
      apiFetch<Page<PersonListItem>>(`/api/v1/crm/people?${toQuery({ search: personQuery, page_size: 8 })}`).then((page) => setPersonHits(page.items)).catch(() => setPersonHits([]));
    }, 250);
    return () => clearTimeout(handle);
  }, [personQuery]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const payload = projectPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      const next = await apiFetch<ProjectDetail>(`/api/v1/crm/projects/${params.id}`, { method: "PATCH", body: JSON.stringify(payload.body) });
      setProject(next);
      setForm(projectToForm(next));
      setSuccess("Project saved.");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save project");
    }
  }

  async function unlink(path: string) {
    await apiFetch(path, { method: "DELETE" });
    setSuccess("Relationship removed. The other record is still in the CRM.");
    await load();
  }

  if (loading) return <p className="empty">Loading project…</p>;
  if (!project || !form) return <div className="error-banner">{error || "Project not found"}</div>;

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <p className="crumb"><Link href="/projects">Projects</Link></p>
          <h1 className="page-title">{project.name}</h1>
          <StatusBadge status={project.data_status} /> <IdentificationBadge status={project.identification_status} />
          <TagSelector kind="projects" id={project.id} tags={project.tags || []} onChange={() => void load()} />
        </div>
        <div className="row-actions">
          <button type="submit" form="project-form" className="btn">Save</button>
          <button type="button" className="btn danger" onClick={() => setConfirmDelete(true)}>Delete</button>
        </div>
      </div>
      <Banners error={error} success={success} />
      <form id="project-form" onSubmit={onSave}>
        <ProjectIdentity form={form} onChange={setForm} projectTypes={lookups.projectTypes} industries={lookups.industries} statuses={lookups.projectStatuses} currentType={project.project_type} currentIndustry={project.industry} currentStatus={project.status} />
      </form>
      <section className="card" id="companies">
        <h2>Companies</h2>
        {project.company_links.length === 0 ? <p className="empty">No companies linked yet.</p> : null}
        {project.company_links.map((link) => (
          <div className="link-row" key={link.id}>
            <div><Link href={`/companies/${link.company.id}`}>{link.company.name}</Link><div className="cell-sub">{link.relationship_type || "Linked"}</div></div>
            <button type="button" className="btn secondary btn-sm" onClick={() => unlink(`/api/v1/crm/projects/${project.id}/companies/${link.id}`)}>Remove link</button>
          </div>
        ))}
        <form className="stack" onSubmit={async (event) => {
          event.preventDefault();
          const body = newCompany ? { company: { name: companyName }, relationship_type: companyRelation || null } : { company_id: companyId, relationship_type: companyRelation || null };
          if (!newCompany && !companyId) return setError("Choose a company or create one.");
          try {
            await apiFetch(`/api/v1/crm/projects/${project.id}/companies`, { method: "POST", body: JSON.stringify(body) });
            setCompanyName("");
            setCompanyRelation("");
            setCompanyId("");
            setSuccess("Company linked.");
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
          <input placeholder="Relationship type" value={companyRelation} onChange={(event) => setCompanyRelation(event.target.value)} />
          <button type="submit" className="btn btn-sm">Link company</button>
        </form>
      </section>
      <section className="card" id="people">
        <h2>People</h2>
        {project.people.length === 0 ? <p className="empty">No people linked yet.</p> : null}
        {project.people.map((link) => (
          <div className="link-row" key={link.id}>
            <div><Link href={`/people/${link.person.id}`}>{link.person.full_name}</Link><div className="cell-sub">{link.role || "Participant"}</div></div>
            <button type="button" className="btn secondary btn-sm" onClick={() => unlink(`/api/v1/crm/projects/${project.id}/people/${link.id}`)}>Remove link</button>
          </div>
        ))}
        <form className="stack" onSubmit={async (event) => {
          event.preventDefault();
          const body = newPerson ? { person: { full_name: personName }, role: role || null } : { person_id: personId, role: role || null };
          if (!newPerson && !personId) return setError("Choose a person or create one.");
          try {
            await apiFetch(`/api/v1/crm/projects/${project.id}/people`, { method: "POST", body: JSON.stringify(body) });
            setPersonName("");
            setRole("");
            setPersonId("");
            setSuccess("Person linked.");
            await load();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not link person");
          }
        }}>
          <label className="check-row"><input type="checkbox" checked={newPerson} onChange={(event) => setNewPerson(event.target.checked)} /> Create a new person</label>
          {newPerson ? <input placeholder="Full name" value={personName} onChange={(event) => setPersonName(event.target.value)} /> : (
            <>
              <input placeholder="Search people" value={personQuery} onChange={(event) => setPersonQuery(event.target.value)} />
              <div className="search-results">{personHits.map((hit) => <button type="button" key={hit.id} className={personId === hit.id ? "active" : ""} onClick={() => setPersonId(hit.id)}>{hit.full_name}</button>)}</div>
            </>
          )}
          <input placeholder="Role on this project" value={role} onChange={(event) => setRole(event.target.value)} />
          <button type="submit" className="btn btn-sm">Link person</button>
        </form>
      </section>
      <form onSubmit={onSave}>
        <ProjectExtras form={form} onChange={setForm} />
        <button type="submit" className="btn">Save</button>
      </form>
      {confirmDelete ? (
        <Modal title="Delete project" onClose={() => setConfirmDelete(false)}>
          <p>Delete {project.name}? Companies and people remain in the CRM.</p>
          <button type="button" className="btn danger" onClick={async () => {
            await apiFetch(`/api/v1/crm/projects/${project.id}`, { method: "DELETE" });
            router.push("/projects");
          }}>Delete project</button>
        </Modal>
      ) : null}
    </div>
  );
}
