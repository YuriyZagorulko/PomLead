"use client";

import { FormActions } from "@/components/settings/FormActions";
import { FormField } from "@/components/settings/FormField";
import { SettingsCard } from "@/components/settings/SettingsCard";

export type IntegrationItem = {
  kind: string;
  label: string;
  enabled: boolean;
  secret_fields: string[];
  masked_secrets: Record<string, string | null>;
  last_test_status: string | null;
  last_test_message: string | null;
  last_tested_at: string | null;
  provider_capabilities?: Record<string, boolean> | null;
  usage_hint?: Record<string, unknown> | null;
};

type Props = {
  item: IntegrationItem;
  secretDraft: Record<string, string>;
  onSecretChange: (key: string, value: string) => void;
  onToggleEnabled: (enabled: boolean) => void;
  onSave: () => void;
  onTest: () => void;
  busy?: boolean;
};

function statusBadge(status: string | null) {
  if (!status) return <span className="badge">Not tested</span>;
  if (status === "ok" || status === "mock_ok") return <span className="badge badge-success">OK</span>;
  if (status === "skipped" || status === "not_configured") return <span className="badge">{status}</span>;
  return <span className="badge badge-danger">{status}</span>;
}

export function IntegrationProviderCard({
  item,
  secretDraft,
  onSecretChange,
  onToggleEnabled,
  onSave,
  onTest,
  busy,
}: Props) {
  return (
    <SettingsCard
      title={item.label}
      description="Credentials are encrypted at rest and never returned to the browser after save."
      actions={
        <label className="toggle-inline">
          <input type="checkbox" checked={item.enabled} onChange={(e) => onToggleEnabled(e.target.checked)} />
          Enabled
        </label>
      }
    >
      <div className="settings-meta-row">
        {statusBadge(item.last_test_status)}
        {item.last_tested_at ? (
          <span className="settings-meta-text">Last tested {new Date(item.last_tested_at).toLocaleString()}</span>
        ) : null}
      </div>
      {item.last_test_message ? <p className="settings-test-message">{item.last_test_message}</p> : null}
      {item.provider_capabilities ? (
        <p className="settings-meta-text">
          Operations:{" "}
          {Object.entries(item.provider_capabilities)
            .filter(([, v]) => v)
            .map(([k]) => k.replace(/_/g, " "))
            .join(", ") || "run Test connection to detect"}
        </p>
      ) : null}

      <div className="form-grid settings-form-grid">
        {item.secret_fields.map((field) => (
          <FormField
            key={field}
            label={field.replace(/_/g, " ")}
            hint={item.masked_secrets[field] ? `Saved: ${item.masked_secrets[field]}` : "Not configured"}
          >
            <input
              className="input-control"
              type="password"
              autoComplete="off"
              placeholder="Enter new value to replace"
              value={secretDraft[`${item.kind}.${field}`] || ""}
              onChange={(e) => onSecretChange(`${item.kind}.${field}`, e.target.value)}
            />
          </FormField>
        ))}
      </div>

      <FormActions>
        <button type="button" className="btn secondary" disabled={busy} onClick={onSave}>
          Save credentials
        </button>
        <button type="button" className="btn" disabled={busy} onClick={onTest}>
          Test connection
        </button>
      </FormActions>
    </SettingsCard>
  );
}
