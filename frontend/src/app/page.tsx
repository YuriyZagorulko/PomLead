import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { DashboardData } from "@/lib/crm";

function formatWhen(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default async function DashboardPage() {
  let stats: DashboardData | null = null;
  let error: string | null = null;
  try {
    stats = await apiFetch<DashboardData>("/api/v1/crm/dashboard");
  } catch (err) {
    error = err instanceof Error ? err.message : "Failed to load dashboard";
  }

  if (error || !stats) {
    return (
      <>
        <h1 className="page-title">Dashboard</h1>
        <div className="error-banner">{error || "Failed to load dashboard"}</div>
        <p className="empty">The CRM counts come from the PomLead API. Check that the backend is running.</p>
      </>
    );
  }

  const recent = [
    { title: "Recent companies", href: "/companies", rows: stats.recent_companies },
    { title: "Recent projects", href: "/projects", rows: stats.recent_projects },
    { title: "Recent people", href: "/people", rows: stats.recent_people },
  ];

  return (
    <div className="page-wide">
      <h1 className="page-title">Dashboard</h1>
      <p className="page-lead">Companies, projects, and people currently stored in PomLead.</p>
      <div className="card-grid">
        <Link href="/companies" className="stat-card"><div className="stat-label">Companies</div><div className="stat-value">{stats.companies}</div></Link>
        <Link href="/projects" className="stat-card"><div className="stat-label">Projects</div><div className="stat-value">{stats.projects}</div></Link>
        <Link href="/people" className="stat-card"><div className="stat-label">People</div><div className="stat-value">{stats.people}</div></Link>
        <div className="stat-card"><div className="stat-label">Confirmed records</div><div className="stat-value">{stats.confirmed}</div></div>
        <div className="stat-card"><div className="stat-label">Unconfirmed records</div><div className="stat-value">{stats.unconfirmed}</div></div>
      </div>
      <div className="card-grid">
        {recent.map((group) => (
          <div className="panel" key={group.title}>
            <h3>{group.title}</h3>
            {group.rows.length === 0 ? <p className="empty">Nothing added yet.</p> : (
              <table className="data-table">
                <tbody>
                  {group.rows.map((row) => (
                    <tr key={row.id}>
                      <td><Link href={`${group.href}/${row.id}`}>{row.name}</Link></td>
                      <td>{formatWhen(row.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
