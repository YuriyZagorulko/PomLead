"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { AgencyDetail, PARTNER_API, PartnerMeta } from "@/lib/partner";
import { PARTNERSHIP_UNKNOWN, partnershipLabel, toggleInterest } from "@/lib/partner-logic";

/** What the agency told us about formats of working together; filled in by hand after a reply or call. */
export function PartnershipPanel({
  agency,
  meta,
  onSaved,
  onError,
}: {
  agency: AgencyDetail;
  meta: PartnerMeta | null;
  onSaved: (agency: AgencyDetail) => void;
  onError: (message: string) => void;
}) {
  const [interest, setInterest] = useState<string[]>(agency.partnership_interest);
  const [notes, setNotes] = useState(agency.partnership_notes || "");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setInterest(agency.partnership_interest);
    setNotes(agency.partnership_notes || "");
  }, [agency.partnership_interest, agency.partnership_notes]);

  const models = meta?.partnership_models ?? [];
  // Keys stored earlier stay visible even if the format was removed from settings.
  const keys = [...models.map((model) => model.key), ...interest.filter((key) => key !== PARTNERSHIP_UNKNOWN && !models.some((m) => m.key === key))];
  const dirty =
    JSON.stringify([...interest].sort()) !== JSON.stringify([...agency.partnership_interest].sort()) ||
    notes.trim() !== (agency.partnership_notes || "").trim();

  async function save() {
    setBusy(true);
    try {
      const saved = await apiFetch<AgencyDetail>(`${PARTNER_API}/${agency.id}`, {
        method: "PATCH",
        body: JSON.stringify({ partnership_interest: interest, partnership_notes: notes }),
      });
      onSaved(saved);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not save partnership details");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel agency-section">
      <h2>Partnership</h2>
      <div className="form-field">
        Interested in
        <div className="interest-row">
          {keys.map((key) => {
            const model = models.find((item) => item.key === key);
            return (
              <label key={key} className="check-row">
                <input type="checkbox" checked={interest.includes(key)} onChange={(e) => setInterest(toggleInterest(interest, key, e.target.checked))} />
                {partnershipLabel(key, models)}
                {model && !model.enabled ? <span className="cell-sub"> (disabled)</span> : null}
              </label>
            );
          })}
          <label className="check-row">
            <input
              type="checkbox"
              checked={interest.includes(PARTNERSHIP_UNKNOWN)}
              onChange={(e) => setInterest(toggleInterest(interest, PARTNERSHIP_UNKNOWN, e.target.checked))}
            />
            Unknown
          </label>
        </div>
        <span className="field-hint">Set after a reply or call. With Offer “Auto”, messages lead with the chosen format.</span>
      </div>
      <label className="form-field">
        What they said about terms
        <textarea className="input-control" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>
      <div>
        <button type="button" className="btn btn-sm" disabled={busy || !dirty} onClick={save}>
          {busy ? "Saving…" : "Save partnership"}
        </button>
      </div>
    </section>
  );
}
