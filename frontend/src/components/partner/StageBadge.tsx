"use client";

import { EMAIL_STATUS_ICONS, STAGES, STAGE_LABELS, stageTone } from "@/lib/partner-logic";

export function StageBadge({ stage }: { stage: string }) {
  return <span className={`stage-badge stage-${stageTone(stage)}`}>{STAGE_LABELS[stage] || stage}</span>;
}

/** Inline stage editor: a select styled like the badge. */
export function StageSelect({
  stage,
  onChange,
  disabled,
}: {
  stage: string;
  onChange: (stage: string) => void;
  disabled?: boolean;
}) {
  return (
    <select
      aria-label="Stage"
      className={`stage-select stage-${stageTone(stage)}`}
      value={stage}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    >
      {STAGES.map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </select>
  );
}

export function EmailStatusIcon({ status }: { status: string }) {
  const info = EMAIL_STATUS_ICONS[status] || EMAIL_STATUS_ICONS.unknown;
  return (
    <span className={`email-status ${info.tone}`} title={info.label} aria-label={info.label}>
      {info.icon}
    </span>
  );
}
