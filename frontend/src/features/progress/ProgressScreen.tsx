import { useEffect } from "react";
import { useJobPolling } from "./useJobPolling";
import type { JobStages, JobStatus, KolRecord } from "../../api/types";

// Matches the exact `job.stage = "..."` strings set in backend/kol_matcher/api/jobs.py::run_pipeline_phase_a/_phase_b —
// keep these in sync if those functions' stage names change.
const STEPS: { key: string; label: string }[] = [
  { key: "scraping_facebook_page", label: "Scraping Facebook page" },
  { key: "scraping_facebook_posts", label: "Scraping Facebook posts" },
  { key: "building_brand_context", label: "Building brand context" },
  { key: "profiling_brand", label: "Profiling brand (Claude)" },
  { key: "extracting_tiktok_keywords", label: "Extracting TikTok keywords (Claude)" },
  { key: "searching_tiktok", label: "Searching TikTok" },
  { key: "ranking_kols", label: "Ranking creators" },
  { key: "scoring_content_style", label: "Scoring content style (Claude)" },
];
const RESONANCE_STEP = { key: "scoring_resonance", label: "Scoring resonance (Claude)" };
const AFFILIATION_STEP = { key: "detecting_brand_affiliations", label: "Detecting brand affiliations (Claude)" };

function stepNote(stepKey: string, stages: JobStages): string | null {
  switch (stepKey) {
    case "scraping_facebook_page":
      return stages.facebook_page ? "Page profile fetched" : null;
    case "scraping_facebook_posts": {
      const posts = stages.facebook_posts as unknown[] | undefined;
      return posts ? `${posts.length} post(s) fetched` : null;
    }
    case "profiling_brand":
      return stages.brand_profile ? "Brand profile ready" : null;
    case "extracting_tiktok_keywords":
      return stages.tiktok_keywords ? `${stages.tiktok_keywords.length} keyword(s) found` : null;
    case "scoring_content_style": {
      const ranked = stages.ranked_kols as KolRecord[] | undefined;
      return ranked ? `${ranked.length} candidate(s) scored` : null;
    }
    case "scoring_resonance":
    case "detecting_brand_affiliations": {
      const final = stages.final_kols as KolRecord[] | undefined;
      return final ? `${final.length} KOL(s) scored` : null;
    }
    default:
      return null;
  }
}

interface Props {
  jobId: string;
  runResonance: boolean;
  hasCompetitors: boolean;
  onAwaitingApproval: (status: JobStatus) => void;
  onDone: (status: JobStatus) => void;
  onRetry: () => void;
}

export function ProgressScreen({
  jobId,
  runResonance,
  hasCompetitors,
  onAwaitingApproval,
  onDone,
  onRetry,
}: Props) {
  const { status, error } = useJobPolling(jobId);

  const steps = [
    ...STEPS,
    ...(runResonance ? [RESONANCE_STEP] : []),
    ...(hasCompetitors ? [AFFILIATION_STEP] : []),
  ];
  const currentIndex = status ? steps.findIndex((s) => s.key === status.stage) : -1;
  // "awaiting_approval" has no matching step key, so without this every just-completed
  // checkmark would flash away for a frame before KeywordReviewScreen swaps in.
  const allStepsComplete = status?.status === "done" || status?.status === "awaiting_approval";

  useEffect(() => {
    if (status?.status === "awaiting_approval") {
      onAwaitingApproval(status);
    } else if (status?.status === "done") {
      onDone(status);
    }
    // Only re-run when the job's status value itself changes, not on every poll tick
    // (status is a new object reference each time, which would otherwise re-fire this).
  }, [status?.status]);

  return (
    <div className="screen">
      <h1 className="app-title">Analyzing…</h1>

      {error && (
        <div className="card error-card">
          <p className="error-text">Couldn't check job progress: {error}</p>
        </div>
      )}

      <ol className="stepper">
        {steps.map((step, i) => {
          const done = currentIndex > i || allStepsComplete;
          const active = i === currentIndex && !allStepsComplete;
          const note = status ? stepNote(step.key, status.stages) : null;
          return (
            <li
              key={step.key}
              className={`stepper-item ${done ? "is-done" : ""} ${active ? "is-active" : ""}`}
            >
              <span className="stepper-marker">{done ? "✓" : i + 1}</span>
              <span className="stepper-label">{step.label}</span>
              {note && <span className="stepper-note">{note}</span>}
            </li>
          );
        })}
      </ol>

      {status?.status === "failed" && (
        <div className="card error-card">
          <p className="error-text">Something went wrong: {status.error}</p>
          <button type="button" className="btn-primary" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}
    </div>
  );
}
