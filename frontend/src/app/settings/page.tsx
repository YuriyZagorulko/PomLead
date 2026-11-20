import Link from "next/link";
import { SettingsSection } from "@/components/settings/SettingsSection";

export default function SettingsOverviewPage() {
  return (
    <SettingsSection title="Overview" description="Choose a section to configure PomLead.">
      <div className="settings-link-grid">
        <Link href="/settings/directories" className="settings-link-card">
          <h3>Directories</h3>
          <p>Company types, industries, project types, and project statuses.</p>
        </Link>
        <Link href="/settings/integrations" className="settings-link-card">
          <h3>Integrations</h3>
          <p>Hunter, Brave Search, email verification, and other data providers.</p>
        </Link>
        <Link href="/settings/ai-agents" className="settings-link-card">
          <h3>AI Agents</h3>
          <p>OpenAI and OpenRouter credentials, models, and connection tests for future agents.</p>
        </Link>
      </div>
    </SettingsSection>
  );
}
