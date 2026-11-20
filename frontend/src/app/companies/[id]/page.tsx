"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { EnrichmentPanel } from "@/components/crm/EnrichmentPanel";
import { TagSelector } from "@/components/crm/tags";
import { CompanyExtras, CompanyIdentity } from "@/components/crm/forms";
import { Banners, IdentificationBadge, Modal, StatusBadge } from "@/components/crm/ui";
import { useLookups } from "@/components/crm/useLookups";
import { apiFetch } from "@/lib/api";
import { CompanyDetail, Page, PersonListItem, ProjectListItem } from "@/lib/crm";
import { CompanyFormState, companyPayload, companyToForm, toQuery } from "@/lib/crm-logic";

export default function CompanyDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const lookups = useLookups();
  const [company, setCompany] = useState<CompanyDetail | null>(null);
  const [form, setForm] = useState<CompanyFormState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [personQuery, setPersonQuery] = useState("");
  const [personHits, setPersonHits] = useState<PersonListItem[]>([]);
  const [personId, setPersonId] = useState<number | "">("");
  const [jobTitle, setJobTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [relationshipType, setRelationshipType] = useState("");
  const [newPerson, setNewPerson] = useState(false);
  const [personFirst, setPersonFirst] = useState("");
  const [personLast, setPersonLast] = useState("");
  const [personEmail, setPersonEmail] = useState("");
  const [projectQuery, setProjectQuery] = useState("");
  const [projectHits, setProjectHits] = useState<ProjectListItem[]>([]);
  const [projectId, setProjectId] = useState<number | "">("");
  const [projectRelation, setProjectRelation] = useState("");
  const [newProject, setNewProject] = useState(false);
  const [projectName, setProjectName] = useState("");

  async function load() {
    setLoading(true);
    try {
      const next = await apiFetch<CompanyDetail>(`/api/v1/crm/companies/${params.id}`);
      setCompany(next);
      setForm(companyToForm(next));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load company");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [params.id]);

  useEffect(() => {
    if (personQuery.trim().length < 1) {
      setPersonHits([]);
      return;
    }
    const handle = setTimeout(() => {
      apiFetch<Page<PersonListItem>>(`/api/v1/crm/people?${toQuery({ search: personQuery, page_size: 8 })}`)
        .then((page) => setPersonHits(page.items))
        .catch(() => setPersonHits([]));
    }, 250);
    return () => clearTimeout(handle);
  }, [personQuery]);

  useEffect(() => {
    if (projectQuery.trim().length < 1) {
      setProjectHits([]);
      return;
    }
    const handle = setTimeout(() => {
      apiFetch<Page<ProjectListItem>>(`/api/v1/crm/projects?${toQuery({ search: projectQuery, page_size: 8 })}`)
        .then((page) => setProjectHits(page.items))
        .catch(() => setProjectHits([]));
    }, 250);
    return () => clearTimeout(handle);
  }, [projectQuery]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const payload = companyPayload(form);
    if (!payload.ok) {
      setError(payload.error);
      return;
    }
    try {
      const next = await apiFetch<CompanyDetail>(`/api/v1/crm/companies/${params.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload.body),
      });
      setCompany(next);
      setForm(companyToForm(next));
      setSuccess("Company saved.");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save company");
    }
  }

  async function linkPerson(event: FormEvent) {
    event.preventDefault();
    const body = newPerson
      ? { person: { first_name: personFirst, last_name: personLast, primary_email: personEmail || null, job_title: jobTitle || null }, job_title: jobTitle || null, department: department || null, relationship_type: relationshipType || null }
      : { person_id: personId, job_title: jobTitle || null, department: department || null, relationship_type: relationshipType || null };
    if (!newPerson && !personId) {
      setError("Choose a person or create one.");
      return;
    }
    try {
      await apiFetch(`/api/v1/crm/companies/${params.id}/people`, { method: "POST", body: JSON.stringify(body) });
      setJobTitle("");
      setDepartment("");
      setRelationshipType("");
      setPersonId("");
      setPersonFirst("");
      setPersonLast("");
      setPersonEmail("");
      setSuccess("Person linked.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not link person");
    }
  }

  async function linkProject(event: FormEvent) {
    event.preventDefault();
    const body = newProject
      ? { project: { name: projectName }, relationship_type: projectRelation || null }
      : { project_id: projectId, relationship_type: projectRelation || null };
    if (!newProject && !projectId) {
      setError("Choose a project or create one.");
      return;
    }
    try {
      await apiFetch(`/api/v1/crm/companies/${params.id}/projects`, { method: "POST", body: JSON.stringify(body) });
      setProjectName("");
      setProjectRelation("");
      setProjectId("");
      setSuccess("Project linked.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not link project");
    }
  }

  async function unlink(path: string) {
    try {
      await apiFetch(path, { method: "DELETE" });
      setSuccess("Relationship removed. The other record is still in the CRM.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove relationship");
    }
  }

  if (loading) return <p className="empty">Loading company…</p>;
  if (!company || !form) {
    return (
      <>
        <h1 className="page-title">Company</h1>
        <div className="error-banner">{error || "Company not found"}</div>
      </>
    );
  }

  return (
    <div className="page-wide">
      <div className="page-header">
        <div>
          <p className="crumb"><Link href="/companies">Companies</Link></p>
          <h1 className="page-title">{company.name}</h1>
          <StatusBadge status={company.data_status} /> <IdentificationBadge status={company.identification_status} />
          <TagSelector kind="companies" id={company.id} tags={company.tags || []} onChange={() => void load()} />
        </div>
        <div className="row-actions">
          <button type="submit" form="company-form" className="btn">Save</button>
          <button type="button" className="btn danger" onClick={() => setConfirmDelete(true)}>Delete</button>
        </div>
      </div>
      <Banners error={error} success={success} />
      <form id="company-form" onSubmit={onSave}>
        <CompanyIdentity
          form={form}
          onChange={setForm}
          companyTypes={lookups.companyTypes}
          industries={lookups.industries}
          currentType={company.company_type}
          currentIndustry={company.industry}
        />
      </form>
      <section className="card section-anchor" id="projects">
        <h2>Projects</h2>
        {company.projects.length === 0 ? <p className="empty">No projects linked yet.</p> : null}
        {company.projects.map((link) => (
          <div className="link-row" key={link.id}>
            <div>
              <Link href={`/projects/${link.project.id}`}>{link.project.name}</Link>
              <div className="cell-sub">{link.relationship_type || "Linked"}</div>
            </div>
            <button type="button" className="btn secondary btn-sm" onClick={() => unlink(`/api/v1/crm/companies/${company.id}/projects/${link.id}`)}>Remove link</button>
          </div>
        ))}
        <form onSubmit={linkProject} className="stack">
          <label className="check-row"><input type="checkbox" checked={newProject} onChange={(event) => setNewProject(event.target.checked)} /> Create a new project</label>
          {newProject ? <input placeholder="Project name" value={projectName} onChange={(event) => setProjectName(event.target.value)} /> : (
            <>
              <input placeholder="Search projects" value={projectQuery} onChange={(event) => setProjectQuery(event.target.value)} />
              <div className="search-results">
                {projectHits.map((hit) => (
                  <button type="button" key={hit.id} className={projectId === hit.id ? "active" : ""} onClick={() => setProjectId(hit.id)}>{hit.name}</button>
                ))}
              </div>
            </>
          )}
          <input placeholder="Relationship type" value={projectRelation} onChange={(event) => setProjectRelation(event.target.value)} />
          <button type="submit" className="btn btn-sm">Link project</button>
        </form>
      </section>
      <section className="card section-anchor" id="people">
        <h2>People</h2>
        {company.people.length === 0 ? <p className="empty">No people linked yet.</p> : null}
        {company.people.map((link) => (
          <div className="link-row" key={link.id}>
            <div>
              <Link href={`/people/${link.person.id}`}>{link.person.full_name}</Link>
              <div className="cell-sub">{[link.job_title, link.department, link.relationship_type, link.is_current ? "Current" : "Past"].filter(Boolean).join(" · ")}</div>
            </div>
            <button type="button" className="btn secondary btn-sm" onClick={() => unlink(`/api/v1/crm/companies/${company.id}/people/${link.id}`)}>Remove link</button>
          </div>
        ))}
        <form onSubmit={linkPerson} className="stack">
          <label className="check-row"><input type="checkbox" checked={newPerson} onChange={(event) => setNewPerson(event.target.checked)} /> Create a new person</label>
          {newPerson ? (
            <div className="form-grid">
              <input placeholder="First name" value={personFirst} onChange={(event) => setPersonFirst(event.target.value)} />
              <input placeholder="Last name" value={personLast} onChange={(event) => setPersonLast(event.target.value)} />
              <input placeholder="Email" value={personEmail} onChange={(event) => setPersonEmail(event.target.value)} />
            </div>
          ) : (
            <>
              <input placeholder="Search people by name, title, email, or LinkedIn" value={personQuery} onChange={(event) => setPersonQuery(event.target.value)} />
              <div className="search-results">
                {personHits.map((hit) => (
                  <button type="button" key={hit.id} className={personId === hit.id ? "active" : ""} onClick={() => setPersonId(hit.id)}>
                    {hit.full_name}{hit.job_title ? ` · ${hit.job_title}` : ""}
                  </button>
                ))}
              </div>
            </>
          )}
          <div className="form-grid">
            <input placeholder="Job title at this company" value={jobTitle} onChange={(event) => setJobTitle(event.target.value)} />
            <input placeholder="Department" value={department} onChange={(event) => setDepartment(event.target.value)} />
            <input placeholder="Relationship type" value={relationshipType} onChange={(event) => setRelationshipType(event.target.value)} />
          </div>
          <button type="submit" className="btn btn-sm">Link person</button>
        </form>
      </section>
      <EnrichmentPanel kind="company" id={company.id} />
      <form id="company-extras" onSubmit={onSave}>
        <CompanyExtras form={form} onChange={setForm} />
        <button type="submit" className="btn">Save</button>
      </form>
      {confirmDelete ? (
        <Modal title="Delete company" onClose={() => setConfirmDelete(false)}>
          <p>Delete {company.name}? People and projects remain in the CRM.</p>
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              await apiFetch(`/api/v1/crm/companies/${company.id}`, { method: "DELETE" });
              router.push("/companies");
            }}
          >
            Delete company
          </button>
        </Modal>
      ) : null}
    </div>
  );
}
