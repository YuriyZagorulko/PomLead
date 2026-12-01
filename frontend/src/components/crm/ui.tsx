"use client";

import { ReactNode } from "react";

export function Banners({ error, success }: { error: string | null; success: string | null }) {
  return (
    <>
      {error ? <div className="error-banner">{error}</div> : null}
      {success ? <div className="success-banner">{success}</div> : null}
    </>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="modal modal-wide"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="btn secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  title,
  body,
  confirmLabel,
  busy,
  onConfirm,
  onClose,
}: {
  title: string;
  body: string;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Modal title={title} onClose={onClose}>
      <p>{body}</p>
      <div className="row-actions">
        <button type="button" className="btn danger" disabled={busy} onClick={onConfirm}>
          {confirmLabel}
        </button>
        <button type="button" className="btn secondary" onClick={onClose}>
          Cancel
        </button>
      </div>
    </Modal>
  );
}

export function Pager({
  page,
  pageSize,
  total,
  onPage,
  pageSizes,
  onPageSize,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  pageSizes?: number[];
  onPageSize?: (pageSize: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const windowStart = Math.max(1, Math.min(page - 2, pages - 4));
  const windowEnd = Math.min(pages, windowStart + 4);
  const numbered: number[] = [];
  for (let n = windowStart; n <= windowEnd; n += 1) numbered.push(n);

  return (
    <div className="pagination">
      <button type="button" className="btn secondary btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </button>
      {numbered.map((n) => (
        <button
          key={n}
          type="button"
          className={n === page ? "btn btn-sm page-num active" : "btn secondary btn-sm page-num"}
          onClick={() => onPage(n)}
        >
          {n}
        </button>
      ))}
      <span>
        Page {page} of {pages} · {total} {total === 1 ? "record" : "records"}
      </span>
      <button type="button" className="btn secondary btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Next
      </button>
      {pageSizes && onPageSize ? (
        <label className="pagination-size">
          Per page{" "}
          <select value={pageSize} onChange={(event) => onPageSize(Number(event.target.value))}>
            {pageSizes.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${status === "confirmed" ? "ok" : "warn"}`}>{status === "confirmed" ? "Confirmed" : "Unconfirmed"}</span>;
}

const IDENTIFICATION_LABELS: Record<string, string> = {
  confirmed: "Identified",
  probable: "Probable",
  anonymous: "Anonymous",
  not_a_client: "Not a client",
};

export function IdentificationBadge({ status }: { status: string }) {
  const label = IDENTIFICATION_LABELS[status] || status;
  return <span className={`badge ${status === "confirmed" ? "ok" : status === "not_a_client" ? "warn" : ""}`}>{label}</span>;
}

export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  return (
    <label className="form-field">
      {label}
      {children}
      {hint ? <span className="field-hint">{hint}</span> : null}
    </label>
  );
}

export function LookupSelect({
  value,
  onChange,
  options,
  placeholder,
  current,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { id: number; name: string }[];
  placeholder: string;
  current?: { id: number; name: string } | null;
}) {
  const items = current && !options.some((option) => option.id === current.id) ? [current, ...options] : options;
  return (
    <select className="input-control" value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{placeholder}</option>
      {items.map((option) => (
        <option key={option.id} value={option.id}>
          {option.name}
        </option>
      ))}
    </select>
  );
}

export function SourceEditor({
  sources,
  onChange,
}: {
  sources: { label: string; url: string }[];
  onChange: (sources: { label: string; url: string }[]) => void;
}) {
  return (
    <div className="stack">
      {sources.map((source, index) => (
        <div className="inline-fields" key={index}>
          <input
            aria-label={`Source label ${index + 1}`}
            placeholder="Label"
            value={source.label}
            onChange={(event) => onChange(sources.map((item, i) => (i === index ? { ...item, label: event.target.value } : item)))}
          />
          <input
            aria-label={`Source URL ${index + 1}`}
            placeholder="https://"
            value={source.url}
            onChange={(event) => onChange(sources.map((item, i) => (i === index ? { ...item, url: event.target.value } : item)))}
          />
          <button type="button" className="btn secondary btn-sm" onClick={() => onChange(sources.filter((_, i) => i !== index))}>
            Remove
          </button>
        </div>
      ))}
      <button type="button" className="btn secondary btn-sm" onClick={() => onChange([...sources, { label: "", url: "" }])}>
        Add source
      </button>
    </div>
  );
}
