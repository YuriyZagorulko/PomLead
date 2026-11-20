"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Lookup } from "@/lib/crm";

export function useLookups(includeInactive = false) {
  const [lookups, setLookups] = useState<Lookup[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  function reload() {
    const path = includeInactive ? "/api/v1/crm/lookups?include_inactive=true" : "/api/v1/crm/lookups";
    apiFetch<Lookup[]>(path)
      .then((rows) => {
        setLookups(rows);
        setError(null);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load directories"))
      .finally(() => setReady(true));
  }

  useEffect(() => {
    reload();
  }, [includeInactive]);

  return {
    error,
    ready,
    reload,
    lookups,
    companyTypes: lookups.filter((item) => item.kind === "company_type"),
    industries: lookups.filter((item) => item.kind === "industry"),
    projectTypes: lookups.filter((item) => item.kind === "project_type"),
    projectStatuses: lookups.filter((item) => item.kind === "project_status"),
  };
}
