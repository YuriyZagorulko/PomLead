"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const topLinks = [
  { href: "/", label: "Dashboard", exact: true },
  { href: "/lead-finder", label: "Lead Finder" },
  { href: "/discovery-jobs", label: "Discovery Jobs" },
  { href: "/companies", label: "Leads" },
  { href: "/contacts", label: "Contacts" },
  { href: "/email-discovery", label: "Email Discovery" },
  { href: "/people-search", label: "People Search" },
  { href: "/campaigns", label: "Campaigns" },
  { href: "/sequences", label: "Sequences" },
];

const settingsChildren = [
  { href: "/settings", label: "Overview", exact: true },
  { href: "/settings/integrations", label: "Integrations" },
  { href: "/settings/ai-agents", label: "AI Agents" },
];

function isActive(pathname: string, href: string, exact?: boolean): boolean {
  if (exact) {
    return pathname === href;
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function isSettingsSection(pathname: string): boolean {
  return pathname === "/settings" || pathname.startsWith("/settings/");
}

export function Sidebar() {
  const pathname = usePathname();
  const inSettings = isSettingsSection(pathname);
  const [settingsOpen, setSettingsOpen] = useState(inSettings);

  useEffect(() => {
    if (inSettings) {
      setSettingsOpen(true);
    }
  }, [inSettings]);

  return (
    <aside className="sidebar">
      <div className="brand">
        Pom<span>Lead</span>
      </div>
      <nav>
        {topLinks.map((l) => {
          const active = l.exact
            ? pathname === l.href
            : pathname === l.href || pathname.startsWith(`${l.href}/`);
          return (
            <Link key={l.href} href={l.href} className={`nav-link${active ? " active" : ""}`}>
              {l.label}
            </Link>
          );
        })}

        <div className={`nav-group${inSettings ? " active" : ""}`}>
          <div className="nav-group-header">
            <Link href="/settings" className={`nav-link nav-link-parent${inSettings ? " active" : ""}`}>
              Settings
            </Link>
            <button
              type="button"
              className="nav-group-toggle"
              aria-expanded={settingsOpen}
              aria-label={settingsOpen ? "Collapse Settings menu" : "Expand Settings menu"}
              onClick={() => setSettingsOpen((o) => !o)}
            >
              {settingsOpen ? "▾" : "▸"}
            </button>
          </div>
          {settingsOpen ? (
            <div className="nav-submenu">
              {settingsChildren.map((child) => {
                const active = isActive(pathname, child.href, child.exact);
                return (
                  <Link
                    key={child.href}
                    href={child.href}
                    className={`nav-link nav-sublink${active ? " active" : ""}`}
                  >
                    {child.label}
                  </Link>
                );
              })}
            </div>
          ) : null}
        </div>
      </nav>
    </aside>
  );
}
