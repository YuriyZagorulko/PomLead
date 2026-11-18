"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  IntegrationProviderCard,
  type IntegrationItem,
} from "@/components/settings/IntegrationProviderCard";
import { SettingsSection } from "@/components/settings/SettingsSection";

export default function SettingsIntegrationsPage() {
  const [items, setItems] = useState<IntegrationItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [secretDraft, setSecretDraft] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busyKind, setBusyKind] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await apiFetch<IntegrationItem[]>("/api/v1/settings/integrations");
      setItems(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load settings");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function toggleEnabled(kind: string, enabled: boolean) {
    setBusyKind(kind);
    try {
      await apiFetch(`/api/v1/settings/integrations/${kind}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled }),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed");
    } finally {
      setBusyKind(null);
    }
  }

  async function saveSecrets(kind: string, fields: string[]) {
    const secrets: Record<string, string> = {};
    for (const f of fields) {
      const v = secretDraft[`${kind}.${f}`];
      if (v) secrets[f] = v;
    }
    if (Object.keys(secrets).length === 0) {
      setMessage("Enter at least one new credential value to save.");
      return;
    }
    setBusyKind(kind);
    try {
      await apiFetch(`/api/v1/settings/integrations/${kind}`, {
        method: "PATCH",
        body: JSON.stringify({ secrets }),
      });
      setMessage("Credentials saved (encrypted server-side).");
      setSecretDraft({});
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusyKind(null);
    }
  }

  async function testConnection(kind: string) {
    setBusyKind(kind);
    try {
      const res = await apiFetch<{ ok: boolean; message: string }>(`/api/v1/settings/integrations/${kind}/test`, {
        method: "POST",
      });
      setMessage(res.message);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Test failed");
    } finally {
      setBusyKind(null);
    }
  }

  return (
    <SettingsSection
      title="Integrations"
      description="API keys are stored encrypted on the server using SECRET_KEY-derived Fernet encryption."
    >
      {error ? <div className="error-banner">{error}</div> : null}
      {message ? <div className="notice-banner">{message}</div> : null}

      <div className="settings-stack">
        {items.map((item) => (
          <IntegrationProviderCard
            key={item.kind}
            item={item}
            secretDraft={secretDraft}
            busy={busyKind === item.kind}
            onSecretChange={(key, value) => setSecretDraft((d) => ({ ...d, [key]: value }))}
            onToggleEnabled={(enabled) => toggleEnabled(item.kind, enabled)}
            onSave={() => saveSecrets(item.kind, item.secret_fields)}
            onTest={() => testConnection(item.kind)}
          />
        ))}
      </div>
    </SettingsSection>
  );
}
