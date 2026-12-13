import { useEffect, useRef, useState } from "react";
import { ApiError, getJobStatus } from "../../api/client";
import type { JobStatus } from "../../api/types";

const POLL_INTERVAL_MS = 3000;

export function useJobPolling(jobId: string | null) {
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    setStatus(null);
    setError(null);
    if (!jobId) return;

    let cancelled = false;

    async function poll() {
      try {
        const result = await getJobStatus(jobId as string);
        if (cancelled) return;
        setStatus(result);
        setError(null);
        if (result.status === "queued" || result.status === "running") {
          timerRef.current = window.setTimeout(poll, POLL_INTERVAL_MS);
        }
      } catch (err) {
        if (cancelled) return;
        // A 404 means the job is gone for good (in-memory store, doesn't survive a
        // restart) — anything else is plausibly transient, so keep polling instead.
        const jobIsGone = err instanceof ApiError && err.status === 404;
        setError(
          err instanceof ApiError
            ? jobIsGone
              ? `${err.message} (the job may be gone for good if the server restarted)`
              : err.message
            : "Failed to reach the API server. Retrying…",
        );
        if (!jobIsGone) {
          timerRef.current = window.setTimeout(poll, POLL_INTERVAL_MS);
        }
      }
    }

    poll();

    return () => {
      cancelled = true;
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [jobId]);

  return { status, error };
}
