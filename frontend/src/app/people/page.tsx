"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TagBadge, TagFilter } from "@/components/crm/tags";
import { PersonExtras, PersonIdentity } from "@/components/crm/forms";
import { Banners, Modal, Pager, StatusBadge } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { Page, PersonListItem, crmPath, downloadCsv, importCsv } from "@/lib/crm";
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
  const [selection, setSelection] = useState<Set<number>>(new Set());
  const [selectionMode, setSelectionMode] = useState<"current" | "all">("current");
  const [selectionCount, setSelectionCount] = useState(0);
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
      const query = new URLSearchParams(
        toQuery({
          page: requestPage,
          page_size: 20,
          search,
          country,
          job_title: jobTitle,
          company_id: companyId,
          sort,
          direction,
          tag_match: tagState.match,
        })
      );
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
    // Clear selection when sorting changes
    setSelection(new Set());
    setSelectionMode("current");
    setSelectionCount(0);
    if (typeof window !== "undefined") {
      localStorage.removeItem("people_selection");
    }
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

  function toggleSelection(personId: number) {
    setSelection((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(personId)) {
        newSet.delete(personId);
      } else {
        newSet.add(personId);
      }
      return newSet;
    });
    setSelectionCount(selection.size);
  }

  async function selectAllMatching() {
    setSelectionMode("all");
  }

  function deselectAll() {
    setSelection(new Set());
    setSelectionMode("current");
    setSelectionCount(0);
    if (typeof window !== "undefined") {
      localStorage.removeItem("people_selection");
    }
  }

  function toggleSelectionMode(mode: "current" | "all") {
    if (mode === "current") {
      setSelectionMode("current");
      setSelection(new Set());
      setSelectionCount(0);
      if (typeof window !== "undefined") {
        localStorage.removeItem("people_selection");
      }
    } else {
      setSelectionMode("all");
    }
  }

  const currentPagePersonIds = useMemo(() => {
    if (!data || !data.items) return new Set<number>();
    return new Set(data.items.map((p) => p.id));
  }, [data]);

  const handleRowClick = (personId: number, linkedinUrl: string | null) => {
    if (linkedinUrl && linkedinUrl.trim()) {
      window.open(linkedinUrl, "_blank", { rel: "noopener noreferrer" });
      trackVisit(personId, linkedinUrl);
    }
    toggleSelection(personId);
  };

  async function trackVisit(personId: number, linkedinUrl: string) {
    try {
      await apiFetch("/api/v1/crm/outreach/track-visit", {
        method: "POST",
        body: JSON.stringify({ person_id: personId, linkedin_url: linkedinUrl }),
      });
    } catch (err) {
      console.error("Failed to track visit:", err);
    }
  }

  const selectedPeopleInfo = useMemo(() => {
    if (selectionMode === "all") {
      return { mode: "all", count: selectionCount };
    }
    return { mode: "current", ids: Array.from(selection) };
  }, [selectionMode, selectionCount]);

  const handlePageSizeChange = (newPageSize: number) => {
    setPage(1);
    setSelection(new Set());
    setSelectionMode("current");
    setSelectionCount(0);
    if (typeof window !== "undefined") {
      localStorage.removeItem("people_selection");
    }
    load();
  };

  async function generateMessages() {
    if (selectionCount === 0) return;

    let personIds: number[] | undefined;
    let mode: string;

    if (selectionMode === "all") {
      mode = "matching";
      personIds = undefined;
    } else {
      personIds = Array.from(selection);
      mode = "ids";
    }

    try {
      const response = await apiFetch("/api/v1/crm/outreach/generate", {
        method: "POST",
        body: JSON.stringify({
          mode,
          person_ids: personIds,
          kind: "outreach",
          inline: false,
        }),
      });
      setSuccess("Message generation started.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate messages");
    }
  }

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("people_selection") : null;
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        setSelection(new Set(parsed.ids || []));
        setSelectionMode(parsed.mode || "current");
        setSelectionCount(parsed.count || 0);
      } catch {
        setSelection(new Set());
        setSelectionMode("current");
        setSelectionCount(0);
      }
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      localStorage.setItem(
        "people_selection",
        JSON.stringify({
          mode: selectionMode,
          ids: Array.from(selection),
          count: selectionCount,
        })
      );
    }
  }, [selection, selectionMode, selectionCount]);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <div className="max-w-7xl mx-auto py-6">
        <h1 className="text-2xl font-bold mb-4">People</h1>

        <div className="card z-0">
          <div className="card-body">
            <div className="table-responsive">
              {loading ? (
                <p className="empty">Loading people&hellip;</p>
              ) : null}
              {!loading && data && data.items.length === 0 ? (
                <p className="empty">No people match these filters.</p>
              ) : null}
              {data && data.items.length > 0 ? (
                <div className="table-wrap panel">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>
                          <div className="form-check">
                            <input
                              type="checkbox"
                              className="form-check-input"
                              onClick={(e) => {
                                e.stopPropagation();
                                if (selectionMode === "all") {
                                  if (selectionCount > 0) {
                                    deselectAll();
                                  } else {
                                    selectAllMatching();
                                  }
                                } else {
                                  const currentIds = currentPagePersonIds;
                                  setSelection(currentIds);
                                  setSelectionCount(currentIds.size);
                                  setSelectionMode("current");
                                }
                              }}
                              checked={selectionMode === "all" ? selectionCount > 0 : selection.size > 0}
indeterminate={selectionMode === "all" && selectionCount > 0 && selectionCount < (data?.total || 0) ? true : undefined}
                            />
                          </div>
                        </th>
                        <th>
                          <div className="form-check">
                            <button type="button" className="th-sort" onClick={() => toggleSort("full_name")}>
                              Name
                              {sort === "full_name" && direction && (
                                <span className="sort-icon">
                                  {direction === "asc" ? "&uarr;" : "&darr;"}
                                </span>
                              )}
                            </button>
                          </div>
                        </th>
                        <th>
                          <div className="form-check">
                            <button type="button" className="th-sort" onClick={() => toggleSort("job_title")}>
                              Title
                              {sort === "job_title" && direction && (
                                <span className="sort-icon">
                                  {direction === "asc" ? "&uarr;" : "&darr;"}
                                </span>
                              )}
                            </button>
                          </div>
                        </th>
                        <th>Email</th>
                        <th>
                          <div className="form-check">
                            <button type="button" className="th-sort" onClick={() => toggleSort("country")}>
                              Country
                              {sort === "country" && direction && (
                                <span className="sort-icon">
                                  {direction === "asc" ? "&uarr;" : "&darr;"}
                                </span>
                              )}
                            </button>
                          </div>
                        </th>
                        <th>Employer</th>
                        <th>LinkedIn</th>
                        <th>Verified</th>
                        <th>Status</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.items.map((person) => {
                        const isSelected = selection.has(person.id);
                        const isLinkedInValid = person.linkedin_url && person.linkedin_url.trim();

                        return (
                          <tr
                            key={person.id}
                            onClick={() => handleRowClick(person.id, person.linkedin_url)}
                          >
                            <td>
                              <div className="form-check">
                                <input
                                  type="checkbox"
                                  className="form-check-input"
                                  checked={isSelected}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    toggleSelection(person.id);
                                  }}
                                />
                              </div>
                            </td>
                            <td>{person.full_name}</td>
                            <td>{person.job_title || "&mdash;"}</td>
                            <td>
                              {person.primary_email || "&mdash;"}{person.primary_email ? (
                                <div className="cell-sub">
                                  {person.primary_email_status.replace(/_/g, " ")}
                                </div>
                              ) : null}
                            </td>
                            <td>{person.country || "&mdash;"}</td>
                            <td>
              {person.companies.map((c) => c.name).join(", ") || "&mdash;"}
            </td>
            <td>
              {isLinkedInValid ? (
                <a
                  href={person.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline text-primary"
                >
                  {person.linkedin_url}
                </a>
              ) : (
                <span className="text-muted-foreground">&mdash;</span>
              )}
            </td>
            <td>
              {person.linkedin_url && person.linkedin_url.trim()
                ? <StatusBadge status="verified" />
                : <span className="text-muted-foreground">&mdash;</span>}
            </td>
            <td>
              <span className={person.data_status === "confirmed" ? "badge ok" : "badge warn"}>
                {person.data_status || "&mdash;"}
</span>
            </td>
            <td>
              <button
                type="button"
                className="btn danger btn-sm"
                onClick={(e) => {
                  e.stopPropagation();
                  setPendingDelete(person);
                }}
              >
                Delete
              </button>
            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <Pager
                    page={data?.page || 1}
                    pageSize={data?.page_size || 20}
                    total={data?.total || 0}
                    onPage={setPage}
                    onPageSizeChange={handlePageSizeChange}
                  />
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
                  <p>
                    Delete {pendingDelete.full_name}? Companies and projects stay in the CRM.
                  </p>
                  <button type="button" className="btn danger" onClick={async () => {
                    await apiFetch(`/api/v1/crm/people/${pendingDelete.id}`, { method: "DELETE" });
                    setPendingDelete(null);
                    setSuccess("Person deleted.");
                    await load();
                  }}>
                    Delete person
                  </button>
                </Modal>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
