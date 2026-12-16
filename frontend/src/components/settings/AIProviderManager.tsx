"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { FormActions } from "@/components/settings/FormActions";
import { FormField } from "@/components/settings/FormField";

export type AIConfiguration = {
  id: number;
  name: string;
  provider_type: string;
  provider_label: string;
  runtime: string;
  model_id: string | null;
  custom_model_id: string | null;
  use_custom_model: boolean;
  effective_model: string | null;
  masked_api_key: string | null;
  has_api_key: boolean;
  is_active: boolean;
  connection_status: string;
  last_test_status: string | null;
  last_test_message: string | null;
  last_tested_at: string | null;
  mock_mode: boolean;
  claude_auth_mode?: "oauth_token" | "api_key" | null;
  timeout_sec?: number | null;
  max_budget_usd?: number | null;
};

type CatalogItem = {
  provider_type: string;
  label: string;
  description: string;
  runtime: string;
  test_warning: string | null;
};

type ModelOption = { id: string; name: string };

type ModelListResponse = {
  models: ModelOption[];
  source: string;
  error_code?: string | null;
  message?: string | null;
};

type Props = {
  onMessage: (msg: string) => void;
  onError: (msg: string) => void;
};

function statusLabel(status: string) {
  if (status === "connected") return "Connected";
  if (status === "failed") return "Failed";
  if (status === "not_tested") return "Not tested";
  return status;
}

function mergeModelOptions(list: ModelOption[], selectedId: string | null): ModelOption[] {
  if (!selectedId) return list;
  if (list.some((m) => m.id === selectedId)) return list;
  return [{ id: selectedId, name: `${selectedId} (saved)` }, ...list];
}

export function AIProviderManager({ onMessage, onError }: Props) {
  const [configs, setConfigs] = useState<AIConfiguration[]>([]);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<AIConfiguration | null>(null);
  const [pickedType, setPickedType] = useState<CatalogItem | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [name, setName] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [modelId, setModelId] = useState("");
  const [customModelId, setCustomModelId] = useState("");
  const [useCustom, setUseCustom] = useState(false);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [modelsSource, setModelsSource] = useState("");
  const [modelsLoading, setModelsLoading] = useState(false);
  const [modelsNotice, setModelsNotice] = useState<string | null>(null);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [claudeMode, setClaudeMode] = useState<"oauth_token" | "api_key">("oauth_token");
  const [timeoutSec, setTimeoutSec] = useState("120");
  const [maxBudget, setMaxBudget] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [list, cat] = await Promise.all([
        apiFetch<AIConfiguration[]>("/api/v1/ai/configurations"),
        apiFetch<CatalogItem[]>("/api/v1/ai/providers"),
      ]);
      setConfigs(list);
      setCatalog(cat);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Failed to load configurations");
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load]);

  const isCursor = pickedType?.provider_type === "cursor";
  const isClaude = pickedType?.provider_type === "claude_code";

  const credentialsAvailable =
    (isClaude && claudeMode === "oauth_token") ||
    Boolean(editing?.has_api_key || apiKey.trim()) ||
    Boolean(editing?.mock_mode || configs[0]?.mock_mode);

  function resetModelListState() {
    setModels([]);
    setModelsSource("");
    setModelsNotice(null);
    setModelsError(null);
  }

  function applyConfigToForm(row: AIConfiguration) {
    setName(row.name);
    setApiKey("");
    setUseCustom(row.use_custom_model);
    setCustomModelId(row.custom_model_id || "");
    const savedModel = row.use_custom_model ? null : row.model_id || "";
    setModelId(savedModel || "");
    setClaudeMode(row.claude_auth_mode === "api_key" ? "api_key" : "oauth_token");
    setTimeoutSec(String(row.timeout_sec || 120));
    setMaxBudget(row.max_budget_usd ? String(row.max_budget_usd) : "");
    resetModelListState();
    if (savedModel) {
      setModels(mergeModelOptions([], savedModel));
    }
  }

  function openCreate(type: CatalogItem) {
    setPickedType(type);
    setEditing(null);
    setName(`${type.label} — Main`);
    setApiKey("");
    setModelId("");
    setCustomModelId("");
    setUseCustom(false);
    setClaudeMode("oauth_token");
    setTimeoutSec("120");
    setMaxBudget("");
    resetModelListState();
    setPickerOpen(false);
    setFormOpen(true);
  }

  function openEdit(row: AIConfiguration) {
    setEditing(row);
    setPickedType(catalog.find((c) => c.provider_type === row.provider_type) || null);
    applyConfigToForm(row);
    setFormOpen(true);
  }

  async function refreshModels(configId?: number) {
    const id = configId ?? editing?.id;
    if (!id) {
      setModelsError("Save the configuration first, then refresh models.");
      return;
    }
    if (!credentialsAvailable) {
      setModelsError("Add and save your API key before loading models.");
      return;
    }

    const preserveId = useCustom ? customModelId : modelId;
    setModelsLoading(true);
    setModelsError(null);
    setModelsNotice(null);
    try {
      const res = await apiFetch<ModelListResponse>(`/api/v1/ai/configurations/${id}/models`);
      const merged = mergeModelOptions(res.models, preserveId || null);
      setModels(merged);
      setModelsSource(res.source);
      if (res.message) {
        setModelsNotice(res.message);
      } else if (res.models.length === 0) {
        setModelsNotice("No models returned. Use custom model ID if you know a valid model.");
      } else {
        onMessage(`Loaded ${res.models.length} model(s) from ${res.source}.`);
      }
      if (preserveId && !useCustom) {
        setModelId(preserveId);
      }
    } catch (e) {
      setModelsError(e instanceof Error ? e.message : "Could not load models");
      setModels([]);
      setModelsSource("");
    } finally {
      setModelsLoading(false);
    }
  }

  async function saveForm() {
    if (!pickedType) return;
    setBusyId(-1);
    try {
      const payload: Record<string, unknown> = {
        name,
        model_id: useCustom ? null : modelId || null,
        custom_model_id: useCustom ? customModelId || null : null,
        use_custom_model: useCustom,
        api_key: apiKey.trim() || undefined,
      };
      if (isClaude) {
        // Claude Code takes only the haiku/sonnet/opus aliases from the list, never a custom ID.
        payload.model_id = modelId || null;
        payload.custom_model_id = null;
        payload.use_custom_model = false;
        const timeout = Number(timeoutSec);
        if (!Number.isFinite(timeout) || timeout < 10 || timeout > 900) {
          onError("Timeout must be between 10 and 900 seconds.");
          return;
        }
        const budget = maxBudget.trim() ? Number(maxBudget) : 0;
        if (!Number.isFinite(budget) || budget < 0 || budget > 100) {
          onError("Max budget must be a number between 0 and 100.");
          return;
        }
        payload.claude_auth_mode = claudeMode;
        payload.timeout_sec = timeout;
        // 0 clears the limit on update; omit it when creating without a limit.
        if (budget > 0 || editing) payload.max_budget_usd = claudeMode === "api_key" ? budget : 0;
        if (claudeMode === "oauth_token") payload.api_key = undefined;
      }

      if (editing) {
        await apiFetch<AIConfiguration>(`/api/v1/ai/configurations/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        onMessage("Configuration updated.");
      } else {
        await apiFetch<AIConfiguration>("/api/v1/ai/configurations", {
          method: "POST",
          body: JSON.stringify({
            ...payload,
            provider_type: pickedType.provider_type,
          }),
        });
        onMessage("Configuration saved.");
      }
      setFormOpen(false);
      setEditing(null);
      setPickedType(null);
      await load();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusyId(null);
    }
  }

  async function testConfig(id: number) {
    setBusyId(id);
    try {
      const res = await apiFetch<{ ok: boolean; message: string; mock: boolean }>(
        `/api/v1/ai/configurations/${id}/test`,
        { method: "POST" }
      );
      onMessage(res.mock ? `[Mock] ${res.message}` : res.message);
      await load();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Test failed");
    } finally {
      setBusyId(null);
    }
  }

  async function setActive(id: number) {
    setBusyId(id);
    try {
      await apiFetch(`/api/v1/ai/configurations/${id}/active`, { method: "PUT" });
      onMessage("Active provider updated.");
      await load();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Could not set active");
    } finally {
      setBusyId(null);
    }
  }

  async function deleteConfig(row: AIConfiguration) {
    if (!confirm(`Delete configuration "${row.name}"?`)) return;
    setBusyId(row.id);
    try {
      await apiFetch(`/api/v1/ai/configurations/${row.id}`, { method: "DELETE" });
      onMessage("Configuration deleted.");
      await load();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  }

  const canRefreshModels = Boolean(editing?.id) && credentialsAvailable && !modelsLoading;
  const modelSelectDisabled = useCustom || !credentialsAvailable || (!editing?.id && !apiKey.trim());

  const modelHint = (() => {
    if (useCustom) return "Using a custom model ID. Disable the checkbox to pick from the catalog.";
    if (!editing?.id) {
      return isCursor
        ? "Save the configuration first. Add your Cursor API key, save, then refresh models."
        : "Save the configuration first, then refresh models.";
    }
    if (!credentialsAvailable) {
      return isCursor
        ? "Add and save your Cursor API key first. You can then load and select an available model."
        : "Add and save an API key first, then refresh models.";
    }
    if (models.length === 0 && !modelsLoading) {
      return "Click Refresh models to load the catalog from the provider.";
    }
    return null;
  })();

  return (
    <>
      <div className="settings-toolbar-row">
        <button type="button" className="btn" onClick={() => setPickerOpen(true)}>
          + Add Provider
        </button>
      </div>

      {loading ? <p className="empty">Loading…</p> : null}
      {!loading && configs.length === 0 ? (
        <p className="empty">No provider configurations yet. Click Add Provider to create one.</p>
      ) : null}

      <div className="config-list">
        {configs.map((c) => (
          <article key={c.id} className={`config-row${c.is_active ? " config-row-active" : ""}`}>
            <div className="config-row-main">
              <div className="config-row-title">
                <strong>{c.name}</strong>
                {c.is_active ? <span className="badge badge-success">Active</span> : null}
              </div>
              <div className="config-row-meta">
                <span>{c.provider_label}</span>
                <span>·</span>
                <span>{c.runtime === "agent_runtime" ? "Agent runtime" : "Chat"}</span>
                <span>·</span>
                <span>{c.effective_model || "No model selected"}</span>
                <span>·</span>
                <span>{statusLabel(c.connection_status)}</span>
              </div>
              {c.last_tested_at ? (
                <div className="settings-meta-text">
                  Last test: {new Date(c.last_tested_at).toLocaleString()}
                </div>
              ) : null}
            </div>
            <div className="config-row-actions">
              <button type="button" className="btn secondary btn-sm" disabled={busyId === c.id} onClick={() => openEdit(c)}>
                Configure
              </button>
              <button type="button" className="btn secondary btn-sm" disabled={busyId === c.id} onClick={() => testConfig(c.id)}>
                Test
              </button>
              {!c.is_active ? (
                <button type="button" className="btn secondary btn-sm" disabled={busyId === c.id} onClick={() => setActive(c.id)}>
                  Set active
                </button>
              ) : null}
              <button type="button" className="btn secondary btn-sm danger-text" disabled={busyId === c.id} onClick={() => deleteConfig(c)}>
                Delete
              </button>
            </div>
          </article>
        ))}
      </div>

      {pickerOpen ? (
        <div className="modal-backdrop" onClick={() => setPickerOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Add provider</h3>
            <p className="settings-card-desc">Choose a provider type to configure.</p>
            <div className="provider-picker-grid">
              {catalog.map((c) => (
                <button key={c.provider_type} type="button" className="settings-link-card" onClick={() => openCreate(c)}>
                  <h3>{c.label}</h3>
                  <p>{c.description}</p>
                  {c.test_warning ? <p className="field-hint">{c.test_warning}</p> : null}
                </button>
              ))}
            </div>
            <FormActions>
              <button type="button" className="btn secondary" onClick={() => setPickerOpen(false)}>
                Cancel
              </button>
            </FormActions>
          </div>
        </div>
      ) : null}

      {formOpen && pickedType ? (
        <div className="modal-backdrop" onClick={() => setFormOpen(false)}>
          <div className="modal modal-wide" onClick={(e) => e.stopPropagation()}>
            <h3>{editing ? "Configure" : "New"} {pickedType.label}</h3>
            {pickedType.test_warning ? <div className="notice-banner">{pickedType.test_warning}</div> : null}
            <FormField label="Configuration name" required>
              <input className="input-control" value={name} onChange={(e) => setName(e.target.value)} />
            </FormField>
            {isClaude ? (
              <FormField label="Authentication">
                <label className="checkbox-row">
                  <input type="radio" name="claude-auth" checked={claudeMode === "oauth_token"} onChange={() => setClaudeMode("oauth_token")} />
                  Claude login token (default)
                </label>
                <p className="field-hint">
                  Uses CLAUDE_CODE_OAUTH_TOKEN from .env. Create it with <code>claude setup-token</code>, add it to .env, then recreate
                  pomlead-claude-worker. Usage counts against your Claude plan.
                </p>
                <label className="checkbox-row">
                  <input type="radio" name="claude-auth" checked={claudeMode === "api_key"} onChange={() => setClaudeMode("api_key")} />
                  Anthropic API key (bare mode)
                </label>
                <p className="field-hint">
                  Runs with --bare and this API key. In bare mode the CLAUDE_CODE_OAUTH_TOKEN token is not used.
                </p>
              </FormField>
            ) : null}
            {isClaude && claudeMode === "oauth_token" ? null : (
            <FormField
              label="API key"
              hint={
                editing?.has_api_key
                  ? `Saved (${editing.masked_api_key}). Leave blank to keep existing key.`
                  : isCursor
                    ? "Required before model discovery (unless server mock mode is enabled)."
                    : "Required unless mock mode is enabled on the server."
              }
            >
              <input
                className="input-control"
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                autoComplete="off"
              />
            </FormField>
            )}
            {isClaude ? (
              <div className="form-grid">
                <FormField label="Timeout per run (seconds)" hint="10–900. Default 120.">
                  <input className="input-control" type="number" min={10} max={900} value={timeoutSec} onChange={(e) => setTimeoutSec(e.target.value)} />
                </FormField>
                {claudeMode === "api_key" ? (
                  <FormField label="Max budget per run (USD)" hint="Optional. Passed as --max-budget-usd. Leave empty for no limit.">
                    <input className="input-control" type="number" min={0} step="0.01" value={maxBudget} onChange={(e) => setMaxBudget(e.target.value)} />
                  </FormField>
                ) : null}
              </div>
            ) : null}
            <FormField label="Model">
              <div className="input-row">
                <select
                  className="input-control"
                  disabled={modelSelectDisabled}
                  value={modelId}
                  onChange={(e) => setModelId(e.target.value)}
                >
                  <option value="">
                    {!credentialsAvailable
                      ? "Save API key first…"
                      : models.length === 0
                        ? "Refresh models to load…"
                        : "Select model…"}
                  </option>
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.id})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn secondary btn-sm"
                  onClick={() => refreshModels()}
                  disabled={!canRefreshModels}
                >
                  {modelsLoading ? "Loading…" : "Refresh models"}
                </button>
              </div>
              {modelHint ? <p className="field-hint">{modelHint}</p> : null}
              {modelsSource ? <p className="field-hint">Model list source: {modelsSource}</p> : null}
              {modelsNotice ? <p className="field-hint">{modelsNotice}</p> : null}
              {modelsError ? <p className="field-hint danger-text">{modelsError}</p> : null}
            </FormField>
            {isClaude ? (
              <p className="field-hint">
                Claude Code runs only with haiku, sonnet or opus. This model is the fallback; Partner Outreach can set a model per message type.
              </p>
            ) : (
            <FormField label="Custom model ID">
              <label className="checkbox-row">
                <input type="checkbox" checked={useCustom} onChange={(e) => setUseCustom(e.target.checked)} />
                Use custom model ID
              </label>
              <input
                className="input-control"
                disabled={!useCustom}
                value={customModelId}
                onChange={(e) => setCustomModelId(e.target.value)}
                placeholder={pickedType.provider_type === "openrouter" ? "vendor/model" : "model-id"}
              />
            </FormField>
            )}
            <FormActions>
              <button type="button" className="btn secondary" onClick={() => setFormOpen(false)}>
                Cancel
              </button>
              <button type="button" className="btn" disabled={busyId === -1} onClick={saveForm}>
                Save
              </button>
            </FormActions>
          </div>
        </div>
      ) : null}
    </>
  );
}
