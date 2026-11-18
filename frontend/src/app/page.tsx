import { apiFetch } from "@/lib/api";

type DashboardStats = {
  total_companies: number;
  total_contacts: number;
  total_emails: number;
  verified_emails: number;
  leads_by_country: { country: string; count: number }[];
  leads_by_industry: { industry: string; count: number }[];
  leads_by_status: { status: string; count: number }[];
  recent_discovery_jobs: {
    id: number;
    name: string;
    status: string;
    companies_found: number;
    error_message: string | null;
  }[];
  campaign_stats: Record<string, string | number>;
};

export default async function DashboardPage() {
  let stats: DashboardStats | null = null;
  let error: string | null = null;
  try {
    stats = await apiFetch<DashboardStats>("/api/v1/dashboard/stats");
  } catch (e) {
    error = e instanceof Error ? e.message : "Failed to load dashboard";
  }

  if (error) {
    const hint =
      error === "fetch failed"
        ? "In Docker, the Dashboard loads data on the Next.js server — set API_INTERNAL_URL=http://pomlead-backend:8000 (see .env.example). From your browser, the API should still be at NEXT_PUBLIC_API_URL."
        : "Ensure the backend is running on the configured API URL.";
    return (
      <>
        <h1 className="page-title">Dashboard</h1>
        <div className="error-banner">{error}</div>
        <p className="empty">{hint}</p>
      </>
    );
  }

  if (!stats) return null;

  return (
    <>
      <h1 className="page-title">Dashboard</h1>
      <div className="card-grid">
        <div className="stat-card">
          <div className="stat-label">Companies</div>
          <div className="stat-value">{stats.total_companies}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Contacts</div>
          <div className="stat-value">{stats.total_contacts}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Email addresses</div>
          <div className="stat-value">{stats.total_emails}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Verified emails</div>
          <div className="stat-value">{stats.verified_emails}</div>
        </div>
      </div>

      <div className="card-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}>
        <div className="panel">
          <h3>Leads by country</h3>
          {stats.leads_by_country.length === 0 ? (
            <p className="empty" style={{ padding: "1rem 0" }}>
              No data yet
            </p>
          ) : (
            <table className="data-table">
              <tbody>
                {stats.leads_by_country.map((r) => (
                  <tr key={r.country}>
                    <td>{r.country}</td>
                    <td>{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="panel">
          <h3>Leads by industry</h3>
          {stats.leads_by_industry.length === 0 ? (
            <p className="empty" style={{ padding: "1rem 0" }}>
              No data yet
            </p>
          ) : (
            <table className="data-table">
              <tbody>
                {stats.leads_by_industry.map((r) => (
                  <tr key={r.industry}>
                    <td>{r.industry}</td>
                    <td>{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="panel">
          <h3>Leads by status</h3>
          {stats.leads_by_status.length === 0 ? (
            <p className="empty" style={{ padding: "1rem 0" }}>
              No data yet
            </p>
          ) : (
            <table className="data-table">
              <tbody>
                {stats.leads_by_status.map((r) => (
                  <tr key={r.status}>
                    <td>{r.status}</td>
                    <td>{r.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="panel">
        <h3>Recent discovery jobs</h3>
        {stats.recent_discovery_jobs.length === 0 ? (
          <p className="empty" style={{ padding: "1rem 0" }}>
            No discovery jobs yet (Stage 2)
          </p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th>Found</th>
              </tr>
            </thead>
            <tbody>
              {stats.recent_discovery_jobs.map((j) => (
                <tr key={j.id}>
                  <td>{j.name}</td>
                  <td>{j.status}</td>
                  <td>{j.companies_found}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="panel">
        <h3>Campaign statistics</h3>
        <p style={{ color: "var(--muted)", margin: 0 }}>
          Outreach campaigns are planned for Stage 5. Status: {String(stats.campaign_stats.status)}.
        </p>
      </div>
    </>
  );
}
