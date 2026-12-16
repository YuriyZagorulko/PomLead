"use client";

import { FormEvent, useState } from "react";
import { Activity } from "@/lib/partner";
import { ACTIVITY_LABELS, STAGE_LABELS, formatDate } from "@/lib/partner-logic";

function describe(activity: Activity): string | null {
  if (activity.type === "stage_change") {
    const from = activity.payload.from as string | null;
    const to = activity.payload.to as string;
    const source = activity.payload.source as string | undefined;
    const arrow = from ? `${STAGE_LABELS[from] || from} → ${STAGE_LABELS[to] || to}` : `Set to ${STAGE_LABELS[to] || to}`;
    return source && source !== "manual" ? `${arrow} (${source.replace(/_/g, " ")})` : arrow;
  }
  return null;
}

export function ActivityFeed({
  activities,
  onAddNote,
}: {
  activities: Activity[];
  onAddNote: (text: string) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!note.trim()) return;
    setBusy(true);
    try {
      await onAddNote(note.trim());
      setNote("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="activity-feed">
      <form onSubmit={submit} className="note-form">
        <textarea className="input-control" rows={2} placeholder="Add a note…" value={note} onChange={(e) => setNote(e.target.value)} />
        <button type="submit" className="btn btn-sm" disabled={busy || !note.trim()}>
          Add note
        </button>
      </form>
      {activities.length === 0 ? <p className="empty">No activity yet.</p> : null}
      <ul className="activity-list">
        {activities.map((activity) => {
          const summary = describe(activity);
          const isTest = activity.payload.test === true;
          return (
            <li key={activity.id} className={`activity activity-${activity.type}`}>
              <div className="activity-head">
                <strong>{ACTIVITY_LABELS[activity.type] || activity.type}</strong>
                {isTest ? <span className="badge warn">test</span> : null}
                {activity.contact_name ? <span className="cell-sub">· {activity.contact_name}</span> : null}
                <span className="activity-time">{formatDate(activity.created_at, true)}</span>
              </div>
              {summary ? <div>{summary}</div> : null}
              {activity.text ? <div className="activity-text">{activity.text}</div> : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
