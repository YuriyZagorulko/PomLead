"use client";

import { FormEvent, useState } from "react";
import { SettingsSection } from "@/components/settings/SettingsSection";
import { Banners } from "@/components/crm/ui";
import { useLookups } from "@/components/crm/useLookups";
import { apiFetch } from "@/lib/api";
import { Lookup } from "@/lib/crm";

const GROUPS: { kind: string; title: string; description: string }[] = [
  { kind: "company_type", title: "Company types", description: "Used on company records. Disabled values stay on existing records and disappear from new forms." },
  { kind: "industry", title: "Industries", description: "Shared by companies and projects. The list is stored in the database, not in the interface." },
  { kind: "project_type", title: "Project types", description: "Classify projects without hard-coding the options." },
  { kind: "project_status", title: "Project statuses", description: "Track where a project is, from planned through archived." },
];

export default function DirectoriesPage() {
  const { lookups, error, ready, reload } = useLookups(true);
  const [name, setName] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function add(kind: string, event: FormEvent) {
    event.preventDefault();
    const value = (name[kind] || "").trim();
    if (!value) return;
    try {
      await apiFetch("/api/v1/crm/lookups", { method: "POST", body: JSON.stringify({ kind, name: value }) });
      setName((current) => ({ ...current, [kind]: "" }));
      setMessage(`${value} added.`);
      setProblem(null);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "Could not add value");
    }
  }

  async function update(item: Lookup, patch: { name?: string; is_active?: boolean }) {
    try {
      await apiFetch(`/api/v1/crm/lookups/${item.id}`, { method: "PATCH", body: JSON.stringify(patch) });
      setMessage("Directory updated.");
      setProblem(null);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "Could not update value");
    }
  }

  return (
    <div>
      <Banners error={problem || error} success={message} />
      {GROUPS.map((group) => {
        const rows = lookups.filter((item) => item.kind === group.kind);
        return (
          <SettingsSection key={group.kind} title={group.title} description={group.description}>
            <div className="panel">
              {!ready ? <p className="empty">Loading directories…</p> : rows.length === 0 ? <p className="empty">No values yet.</p> : (
                <table className="data-table">
                  <thead>
                    <tr><th>Name</th><th>Status</th><th></th></tr>
                  </thead>
                  <tbody>
                    {rows.map((item) => (
                      <DirectoryRow key={item.id} item={item} onSave={(next) => update(item, { name: next })} onToggle={() => update(item, { is_active: !item.is_active })} />
                    ))}
                  </tbody>
                </table>
              )}
              <form className="inline-fields" onSubmit={(event) => add(group.kind, event)}>
                <input aria-label={`New ${group.title}`} placeholder="Add a value" value={name[group.kind] || ""} onChange={(event) => setName((current) => ({ ...current, [group.kind]: event.target.value }))} />
                <button type="submit" className="btn btn-sm">Add</button>
              </form>
            </div>
          </SettingsSection>
        );
      })}
    </div>
  );
}

function DirectoryRow({ item, onSave, onToggle }: { item: Lookup; onSave: (name: string) => void; onToggle: () => void }) {
  const [draft, setDraft] = useState(item.name);
  return (
    <tr>
      <td><input aria-label={`Edit ${item.name}`} value={draft} onChange={(event) => setDraft(event.target.value)} /></td>
      <td>{item.is_active ? "Active" : "Disabled"}</td>
      <td className="row-actions">
        <button type="button" className="btn secondary btn-sm" onClick={() => onSave(draft)}>Save</button>
        <button type="button" className="btn secondary btn-sm" onClick={onToggle}>{item.is_active ? "Disable" : "Enable"}</button>
      </td>
    </tr>
  );
}
