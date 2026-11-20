"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { Banners } from "@/components/crm/ui";
import { apiFetch } from "@/lib/api";
import { enrichmentRunBody } from "@/lib/crm-logic";

type Fact = {
  id: number;
  entity_kind: string;
  entity_id: number;
  field_name: string;
  value_text: string | null;
  current_value: string | null;
  source: string;
  source_url: string | null;
  confidence: string;
  review_status: string;
};

type Run = {
  id: number;
  name: string;
  status: string;
  progress_percent: number;
  progress_message: string | null;
  error_message: string | null;
  entities_total: number;
  entities_done: number;
  entities_failed: number;
  credits_used: string;
  estimate: { hunter_credits: number; credit_cap: number; within_cap: boolean; allow_paid: boolean };
};

export default function EnrichmentPage() {
  const [facts, setFacts] = useState<Fact[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [companyId, setCompanyId] = useState("");
  const [personId, setPersonId] = useState("");
  const [confirmPaid, setConfirmPaid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [review, jobs] = await Promise.all([
        apiFetch<Fact[]>("/api/v1/crm/enrichment/facts"),
        apiFetch<Run[]>("/api/v1/crm/enrichment/runs"),
      ]);
      setFacts(review);
      setRuns(jobs);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load enrichment");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function start(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const companyIds = companyId ? [Number(companyId)] : [];
    const personIds = personId ? [Number(personId)] : [];
    if (!companyIds.length && !personIds.length) {
      setError("Enter a company id or a person id.");
      return;
    }
    try {
      const body = enrichmentRunBody({ companyIds, personIds, allowPaid: confirmPaid, confirmPaid });
      const run = await apiFetch<Run>("/api/v1/crm/enrichment/runs", { method: "POST", body: JSON.stringify(body) });
      setMessage(`Estimate: ${run.estimate.hunter_credits} Hunter credits, cap ${run.estimate.credit_cap}. Paid calls are ${run.estimate.allow_paid ? "included" : "off"}.`);
      await apiFetch(`/api/v1/crm/enrichment/runs/${run.id}/start`, { method: "POST", body: JSON.stringify({}) });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the run");
    }
  }

  async function act(runId: number, action: "pause" | "resume" | "cancel" | "retry") {
    setError(null);
    try {
      await apiFetch(`/api/v1/crm/enrichment/runs/${runId}/${action}`, { method: "POST" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the run");
    }
  }

  async function review(fact: Fact, action: "accept" | "reject") {
    setError(null);
    try {
      await apiFetch(`/api/v1/crm/enrichment/facts/${fact.id}/${action}`, {
        method: "POST",
        body: JSON.stringify(action === "reject" ? { note: "Rejected in the queue" } : {}),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed");
    }
  }

  const pending = facts.filter((fact) => fact.review_status === "proposed" || fact.review_status === "needs_review");

  return (
    <div>
      <header className="page-header">
        <div>
          <h1>Enrichment</h1>
          <p>Review proposed company and contact facts. Nothing is written onto a record until you accept it.</p>
        </div>
      </header>
      <Banners error={error} success={message} />
      <section className="card">
        <h2>Start a run</h2>
        <form onSubmit={start} className="stack">
          <div className="form-grid">
            <input placeholder="Company id" value={companyId} onChange={(event) => setCompanyId(event.target.value)} />
            <input placeholder="Person id" value={personId} onChange={(event) => setPersonId(event.target.value)} />
          </div>
          <label className="check-row">
            <input type="checkbox" checked={confirmPaid} onChange={(event) => setConfirmPaid(event.target.checked)} />
            Include paid Hunter lookup. Cap 34 credits. Domain Search and Apollo stay off.
          </label>
          <button type="submit" className="btn">Create and queue</button>
        </form>
      </section>
      <section className="card">
        <h2>Review queue</h2>
        {pending.length === 0 ? <p className="empty">No facts are waiting for review.</p> : null}
        {pending.map((fact) => (
          <div className="link-row" key={fact.id}>
            <div>
              <Link href={fact.entity_kind === "company" ? `/companies/${fact.entity_id}` : `/people/${fact.entity_id}`}>
                {fact.entity_kind} {fact.entity_id}
              </Link>
              <div><strong>{fact.field_name}</strong>: {fact.value_text}</div>
              <div className="cell-sub">Current: {fact.current_value || "empty"} · {fact.source} · {fact.confidence} · {fact.review_status}</div>
              {fact.source_url ? <a href={fact.source_url}>{fact.source_url}</a> : null}
            </div>
            <div className="stack">
              <button type="button" className="btn btn-sm" onClick={() => review(fact, "accept")}>Accept</button>
              <button type="button" className="btn secondary btn-sm" onClick={() => review(fact, "reject")}>Reject</button>
            </div>
          </div>
        ))}
      </section>
      <section className="card">
        <h2>Runs</h2>
        {runs.length === 0 ? <p className="empty">No enrichment runs yet.</p> : null}
        {runs.map((run) => (
          <div className="link-row" key={run.id}>
            <div>
              <strong>{run.name}</strong>
              <div className="cell-sub">{run.status} · {run.entities_done}/{run.entities_total} done · {run.entities_failed} failed · {run.credits_used} credits</div>
              {run.error_message ? <div className="error-banner">{run.error_message}</div> : null}
              {run.progress_message ? <div className="cell-sub">{run.progress_message}</div> : null}
            </div>
            <div className="stack">
              <button type="button" className="btn secondary btn-sm" onClick={() => act(run.id, "pause")}>Pause</button>
              <button type="button" className="btn secondary btn-sm" onClick={() => act(run.id, "resume")}>Resume</button>
              <button type="button" className="btn secondary btn-sm" onClick={() => act(run.id, "cancel")}>Cancel</button>
              <button type="button" className="btn secondary btn-sm" onClick={() => act(run.id, "retry")}>Retry failed</button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
