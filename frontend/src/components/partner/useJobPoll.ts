"use client";

import { useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";
import { GenerationJob, PARTNER_API, jobFinished } from "@/lib/partner";

/** Polls a generation job every 2 s until it finishes. */
export function useJobPoll(initial: GenerationJob | null, onFinish?: (job: GenerationJob) => void) {
  const [job, setJob] = useState<GenerationJob | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const finishRef = useRef(onFinish);
  finishRef.current = onFinish;

  useEffect(() => {
    setJob(initial);
  }, [initial]);

  const jobId = job?.id;
  const finished = jobFinished(job);

  useEffect(() => {
    if (!jobId || finished) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const next = await apiFetch<GenerationJob>(`${PARTNER_API}/generation-jobs/${jobId}`);
        if (cancelled) return;
        setJob(next);
        if (jobFinished(next)) finishRef.current?.(next);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load job progress");
      }
    }, 2000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [jobId, finished]);

  return { job, setJob, error };
}
