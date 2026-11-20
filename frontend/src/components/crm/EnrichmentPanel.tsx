"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { enrichmentRunBody } from "@/lib/crm-logic";

type Fact = {
  id: number;
  field_name: string;
  value_text: string | null;
  current_value: string | null;
  source: string;
  source_url: string | null;
  confidence: string;
  review_status: string;
  evidence_json: string | null;
  review_note: string | null;
};

type Coverage = {
  missing_fields: string[];
  facts: Fact[];
  emails: { id: number; email: string | null; discovery_source: string; observation_status: string; checks: { method: string; result: string }[] }[];
};

export function EnrichmentPanel({ kind, id }: { kind: "company" | "person"; id: number }) {
  const [coverage, setCoverage] = useState<Coverage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [confirmPaid, setConfirmPaid] = useState(false);

  const load = useCallback(async () => {
    try {
      const path = kind === "company" ? "companies" : "people";
      setCoverage(await apiFetch<Coverage>(`/api/v1/crm/enrichment/${path}/${id}/facts`));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load enrichment");
    }
  }, [id, kind]);

  useEffect(() => {
    void load();
  }, [load]);

  async function start(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const body = enrichmentRunBody({
        companyIds: kind === "company" ? [id] : [],
        personIds: kind === "person" ? [id] : [],
        allowPaid: confirmPaid,
        confirmPaid,
      });
      const run = await apiFetch<{ id: number }>(`/api/v1/crm/enrichment/${kind === "company" ? "companies" : "people"}/${id}/enrich`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      await apiFetch(`/api/v1/crm/enrichment/runs/${run.id}/start`, { method: "POST", body: JSON.stringify({ inline: false }) });
      setMessage("Enrichment queued. Review proposed facts before anything is saved.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start enrichment");
    }
  }

  async function review(factId: number, action: "accept" | "reject") {
    setError(null);
    try {
      await apiFetch(`/api/v1/crm/enrichment/facts/${factId}/${action}`, {
        method: "POST",
        body: JSON.stringify(action === "reject" ? { note: "Rejected from the record" } : {}),
      });
      setMessage(action === "accept" ? "Fact accepted. The record stays unconfirmed." : "Fact rejected.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed");
    }
  }

  return (
    <section className="card" id="enrichment">
      <h2>Enrichment</h2>
      <p className="cell-sub">Proposals stay here until you accept them. Accepting a fact does not confirm the record.</p>
      {error ? <div className="error-banner">{error}</div> : null}
      {message ? <div className="notice-banner">{message}</div> : null}
      {coverage ? <p className="cell-sub">Missing: {coverage.missing_fields.length ? coverage.missing_fields.join(", ") : "nothing in the tracked fields"}</p> : null}
      <form onSubmit={start} className="stack">
        <label className="check-row">
          <input type="checkbox" checked={confirmPaid} onChange={(event) => setConfirmPaid(event.target.checked)} />
          Confirm paid Hunter lookup, capped at 34 credits. Domain Search stays off.
        </label>
        <button type="submit" className="btn btn-sm">Queue enrichment</button>
      </form>
      {coverage?.emails.map((item) => (
        <div key={item.id} className="cell-sub">
          {item.email || "No address"} · {item.discovery_source} · {item.observation_status}
          {item.checks.length ? ` · ${item.checks.map((check) => `${check.method}: ${check.result}`).join(", ")}` : ""}
        </div>
      ))}
      {coverage?.facts.map((fact) => (
        <div className="link-row" key={fact.id}>
          <div>
            <strong>{fact.field_name}</strong>
            <div className="cell-sub">Current: {fact.current_value || "empty"}</div>
            <div>Proposed: {fact.value_text}</div>
            <div className="cell-sub">{fact.source} · {fact.confidence} · {fact.review_status}</div>
            {fact.source_url ? <a href={fact.source_url}>{fact.source_url}</a> : null}
          </div>
          {fact.review_status === "proposed" || fact.review_status === "needs_review" ? (
            <div className="stack">
              <button type="button" className="btn btn-sm" onClick={() => review(fact.id, "accept")}>Accept</button>
              <button type="button" className="btn secondary btn-sm" onClick={() => review(fact.id, "reject")}>Reject</button>
            </div>
          ) : null}
        </div>
      ))}
    </section>
  );
}
