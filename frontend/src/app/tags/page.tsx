"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Banners } from "@/components/crm/ui";
import { TagBadge } from "@/components/crm/tags";
import { apiFetch } from "@/lib/api";
import { Tag } from "@/lib/crm";

export default function TagsPage() {
  const [tags, setTags] = useState<Tag[]>([]);
  const [search, setSearch] = useState("");
  const [name, setName] = useState("");
  const [color, setColor] = useState("#1f6f54");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTags(await apiFetch<Tag[]>(`/api/v1/crm/tags?search=${encodeURIComponent(search)}`));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tags");
    }
  }, [search]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      await apiFetch("/api/v1/crm/tags", { method: "POST", body: JSON.stringify({ name, color, description }) });
      setName("");
      setDescription("");
      setSuccess("Tag saved.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the tag");
    }
  }

  async function save(tag: Tag, next: { color?: string; description?: string }) {
    try {
      await apiFetch(`/api/v1/crm/tags/${tag.id}`, { method: "PATCH", body: JSON.stringify(next) });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the tag");
    }
  }

  async function remove(tag: Tag) {
    try {
      await apiFetch(`/api/v1/crm/tags/${tag.id}`, { method: "DELETE" });
      setSuccess("Tag removed. Record provenance is unchanged.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the tag");
    }
  }

  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Tags</h1>
          <p>One catalog for companies, people, and projects. System tags stay in the catalog.</p>
        </div>
      </header>
      <Banners error={error} success={success} />
      <section className="card">
        <form className="stack" onSubmit={create}>
          <div className="form-grid">
            <input placeholder="New tag" value={name} onChange={(event) => setName(event.target.value)} />
            <input type="color" value={color} onChange={(event) => setColor(event.target.value)} />
            <input placeholder="Description" value={description} onChange={(event) => setDescription(event.target.value)} />
          </div>
          <button type="submit" className="btn">Create tag</button>
        </form>
      </section>
      <section className="card">
        <input placeholder="Search tags" value={search} onChange={(event) => setSearch(event.target.value)} />
        {tags.length === 0 ? <p className="empty">No tags match.</p> : null}
        {tags.map((tag) => (
          <div className="link-row" key={tag.id}>
            <div>
              <TagBadge tag={tag} />
              <div className="cell-sub">{tag.company_count || 0} companies · {tag.person_count || 0} people · {tag.project_count || 0} projects</div>
              <div className="cell-sub">{tag.description || "No description"}</div>
            </div>
            <div className="stack">
              <input type="color" defaultValue={tag.color || "#1f6f54"} onBlur={(event) => save(tag, { color: event.target.value })} />
              {tag.is_system ? <span className="cell-sub">System tag</span> : <button type="button" className="btn secondary btn-sm" onClick={() => remove(tag)}>Delete tag</button>}
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
