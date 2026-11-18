"use client";

import { useState } from "react";
import { AIProviderManager } from "@/components/settings/AIProviderManager";

export default function SettingsAIAgentsPage() {
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  return (
    <>
      <header className="settings-section-header">
        <h2>AI Providers</h2>
        <p>Manage AI providers and select the provider used by PomLead agents.</p>
      </header>
      {error ? <div className="error-banner">{error}</div> : null}
      {message ? <div className="notice-banner">{message}</div> : null}
      <AIProviderManager onMessage={setMessage} onError={setError} />
    </>
  );
}
