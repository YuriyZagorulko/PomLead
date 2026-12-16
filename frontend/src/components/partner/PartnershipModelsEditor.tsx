"use client";

import { PartnershipModel } from "@/lib/partner";
import { moveItem, renderTerms, termPlaceholders } from "@/lib/partner-logic";

const PARAM_LABELS: Record<string, string> = {
  percent: "Commission, %",
  months: "Paid for, months",
  payout_days: "Paid within, days after client pays",
};

function blankModel(order: number): PartnershipModel {
  return { key: "", name: "", description: "", terms: "", params: {}, enabled: true, order };
}

/** Editable list of partnership models (formats of working together). List order is the order in messages. */
export function PartnershipModelsEditor({
  models,
  onChange,
}: {
  models: PartnershipModel[];
  onChange: (models: PartnershipModel[]) => void;
}) {
  function update(index: number, patch: Partial<PartnershipModel>) {
    onChange(models.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  function setTerms(index: number, terms: string) {
    // Every {{placeholder}} in the terms gets a number field; values of removed placeholders are dropped.
    const current = models[index].params;
    const params: Record<string, number> = {};
    for (const name of termPlaceholders(terms)) params[name] = name in current ? current[name] : 0;
    update(index, { terms, params });
  }

  return (
    <div className="stack">
      {models.map((model, index) => (
        <div key={index} className={`partnership-model${model.enabled ? "" : " is-disabled"}`}>
          <div className="partnership-model-head">
            <label className="check-row">
              <input type="checkbox" checked={model.enabled} onChange={(e) => update(index, { enabled: e.target.checked })} />
              Enabled
            </label>
            <span className="cell-sub">#{index + 1}</span>
            <span className="grow" />
            <button type="button" className="btn secondary btn-xs" disabled={index === 0} onClick={() => onChange(moveItem(models, index, -1))} aria-label="Move up">
              ↑
            </button>
            <button type="button" className="btn secondary btn-xs" disabled={index === models.length - 1} onClick={() => onChange(moveItem(models, index, 1))} aria-label="Move down">
              ↓
            </button>
            <button type="button" className="btn secondary btn-xs" onClick={() => onChange(models.filter((_, i) => i !== index))}>
              Remove
            </button>
          </div>
          <div className="form-grid">
            <label className="form-field">
              Key
              <input className="input-control" value={model.key} placeholder="e.g. revenue_share"
                onChange={(e) => update(index, { key: e.target.value.trim().toLowerCase() })} />
              <span className="field-hint">Used in agency data and filters; avoid renaming once in use.</span>
            </label>
            <label className="form-field">
              Name
              <input className="input-control" value={model.name} onChange={(e) => update(index, { name: e.target.value })} />
            </label>
          </div>
          <label className="form-field">
            Short description for the prompt
            <textarea className="input-control" rows={2} value={model.description} onChange={(e) => update(index, { description: e.target.value })} />
          </label>
          <label className="form-field">
            Terms
            <textarea className="input-control mono" rows={5} value={model.terms} onChange={(e) => setTerms(index, e.target.value)} />
            <span className="field-hint">
              One condition per line. Use {"{{name}}"} for numbers, e.g. {"{{percent}}"}; each one gets a field below. The agent uses only these terms.
            </span>
          </label>
          {Object.keys(model.params).length ? (
            <div className="form-grid">
              {Object.entries(model.params).map(([name, value]) => (
                <label key={name} className="form-field">
                  {PARAM_LABELS[name] || name}
                  <input className="input-control" type="number" min={0} step="any" value={value}
                    onChange={(e) => update(index, { params: { ...model.params, [name]: Number(e.target.value) } })} />
                </label>
              ))}
            </div>
          ) : null}
          {model.terms.trim() ? (
            <details>
              <summary className="field-hint">Terms as the agent sees them</summary>
              <pre className="terms-preview">{renderTerms(model.terms, model.params)}</pre>
            </details>
          ) : null}
        </div>
      ))}
      <div>
        <button type="button" className="btn secondary btn-sm" onClick={() => onChange([...models, blankModel(models.length + 1)])}>
          Add format
        </button>
      </div>
    </div>
  );
}
