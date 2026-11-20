"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { PRIMARY_NAV, SETTINGS_NAV } from "@/lib/crm-logic";

function isActive(pathname: string, href: string, exact?: boolean): boolean {
  if (exact) return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function Sidebar() {
  const pathname = usePathname();
  const inSettings = pathname === "/settings" || pathname.startsWith("/settings/");
  const [settingsOpen, setSettingsOpen] = useState(inSettings);

  useEffect(() => {
    if (inSettings) setSettingsOpen(true);
  }, [inSettings]);

  return (
    <aside className="sidebar">
      <div className="brand">Pom<span>Lead</span></div>
      <nav>
        {PRIMARY_NAV.map((link) => {
          const active = isActive(pathname, link.href, "exact" in link ? link.exact : false);
          return (
            <Link key={link.href} href={link.href} className={`nav-link${active ? " active" : ""}`}>
              {link.label}
            </Link>
          );
        })}
        <div className={`nav-group${inSettings ? " active" : ""}`}>
          <div className="nav-group-header">
            <Link href="/settings" className={`nav-link nav-link-parent${inSettings ? " active" : ""}`}>Settings</Link>
            <button type="button" className="nav-group-toggle" aria-expanded={settingsOpen} aria-label={settingsOpen ? "Collapse Settings menu" : "Expand Settings menu"} onClick={() => setSettingsOpen((open) => !open)}>
              {settingsOpen ? "▾" : "▸"}
            </button>
          </div>
          {settingsOpen ? (
            <div className="nav-submenu">
              {SETTINGS_NAV.map((child) => {
                const active = isActive(pathname, child.href, "exact" in child ? child.exact : false);
                return (
                  <Link key={child.href} href={child.href} className={`nav-link nav-sublink${active ? " active" : ""}`}>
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
