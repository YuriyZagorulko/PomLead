"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Tag } from "@/lib/crm";
import { parseTagQuery, tagListQuery } from "@/lib/crm-logic";

export function TagBadge({ tag, onRemove }: { tag: Tag; onRemove?: () => void }) {
  return (
    <span className="tag-badge" style={tag.color ? { background: tag.color, color: "#fff" } : undefined}>
      {tag.name}
      {tag.is_system ? <span className="tag-system">system</span> : null}
      {onRemove ? (
        <button type="button" aria-label={`Remove ${tag.name}`} onClick={onRemove}>
          ×
        </button>
      ) : null}
    </span>
  );
}

export function TagSelector({
  kind,
  id,
  tags,
  onChange,
}: {
  kind: "companies" | "people" | "projects";
  id: number;
  tags: Tag[];
  onChange: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [catalog, setCatalog] = useState<Tag[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const assigned = new Set(tags.map((tag) => tag.id));
  const visible = catalog.filter((tag) => tag.name.toLowerCase().includes(query.trim().toLowerCase()));

  useEffect(() => {
    if (!open) return;
    apiFetch<Tag[]>(`/api/v1/crm/tags?search=${encodeURIComponent(query)}`)
      .then(setCatalog)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load tags"));
  }, [open, query]);

  async function assign(tagId: number) {
    setError(null);
    const body = kind === "companies" ? { company_ids: [id] } : kind === "people" ? { person_ids: [id] } : { project_ids: [id] };
    try {
      await apiFetch(`/api/v1/crm/tags/${tagId}/assign`, { method: "POST", body: JSON.stringify(body) });
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the tag");
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!query.trim()) return;
    try {
      const tag = await apiFetch<Tag>("/api/v1/crm/tags", { method: "POST", body: JSON.stringify({ name: query.trim() }) });
      await assign(tag.id);
      setQuery("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the tag");
    }
  }

  async function remove(tagId: number) {
    const singular = kind === "companies" ? "companies" : kind;
    try {
      await apiFetch(`/api/v1/crm/tags/${singular}/${id}/${tagId}`, { method: "DELETE" });
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the tag");
    }
  }

  return (
    <div className="tag-row">
      {tags.map((tag) => (
        <TagBadge key={tag.id} tag={tag} onRemove={() => remove(tag.id)} />
      ))}
      <button type="button" className="btn secondary btn-sm" onClick={() => setOpen((value) => !value)}>
        {open ? "Close tags" : "Add tag"}
      </button>
      {open ? (
        <form className="tag-picker" onSubmit={create}>
          <input placeholder="Search or create a tag" value={query} onChange={(event) => setQuery(event.target.value)} />
          {visible.filter((tag) => !assigned.has(tag.id)).map((tag) => (
            <button type="button" key={tag.id} className="btn secondary btn-sm" onClick={() => assign(tag.id)}>
              {tag.name}
            </button>
          ))}
          {query.trim() && !visible.some((tag) => tag.name.toLowerCase() === query.trim().toLowerCase()) ? (
            <button type="submit" className="btn btn-sm">Create {query.trim()}</button>
          ) : null}
        </form>
      ) : null}
      {error ? <div className="error-banner">{error}</div> : null}
    </div>
  );
}

export function TagFilter() {
  const params = useSearchParams();
  const router = useRouter();
  const [catalog, setCatalog] = useState<Tag[]>([]);
  const [known, setKnown] = useState<Record<string, Tag>>({});
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const selected = useMemo(() => parseTagQuery(params.toString()), [params]);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      apiFetch<Tag[]>(`/api/v1/crm/tags?search=${encodeURIComponent(query)}`)
        .then((rows) => {
          setCatalog(rows);
          setKnown((current) => {
            const next = { ...current };
            for (const tag of rows) next[String(tag.id)] = tag;
            return next;
          });
        })
        .catch(() => setCatalog([]));
    }, 200);
    return () => window.clearTimeout(handle);
  }, [query]);

  function update(ids: string[], match: "any" | "all") {
    const next = new URLSearchParams(params.toString());
    next.delete("tags");
    next.delete("tag_match");
    next.delete("page");
    new URLSearchParams(tagListQuery(ids, match)).forEach((value, key) => next.set(key, value));
    const text = next.toString();
    router.replace(text ? `${window.location.pathname}?${text}` : window.location.pathname);
  }

  function toggle(tag: Tag) {
    const id = String(tag.id);
    const ids = selected.ids.includes(id) ? selected.ids.filter((item) => item !== id) : [...selected.ids, id];
    update(ids, selected.match);
  }

  const selectedTags = selected.ids.map((id) => known[id]).filter((tag): tag is Tag => Boolean(tag));

  return (
    <div className="tag-filter">
      {selectedTags.map((tag) => (
        <TagBadge key={tag.id} tag={tag} onRemove={() => toggle(tag)} />
      ))}
      <select value={selected.match} onChange={(event) => update(selected.ids, event.target.value === "all" ? "all" : "any")} aria-label="How selected tags combine">
        <option value="any">Any selected tag</option>
        <option value="all">All selected tags</option>
      </select>
      <div className="tag-filter-search">
        <input
          placeholder="Search tags"
          value={query}
          aria-label="Search tags"
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
        />
        {open ? (
          <div className="tag-filter-menu">
            {catalog.length === 0 ? <p className="empty">No tags match.</p> : null}
            {catalog.map((tag) => (
              <label
                key={tag.id}
                className="check-row"
                onMouseDown={(event) => {
                  event.preventDefault();
                  toggle(tag);
                }}
              >
                <input type="checkbox" checked={selected.ids.includes(String(tag.id))} readOnly tabIndex={-1} />
                {tag.name}
              </label>
            ))}
          </div>
        ) : null}
      </div>
      {selected.ids.length ? (
        <button type="button" className="btn secondary btn-sm" onClick={() => update([], "any")}>
          Clear tags
        </button>
      ) : null}
    </div>
  );
}
