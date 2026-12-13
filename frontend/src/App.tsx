import { useState } from "react";
import { ApiError, getBrandSnapshot } from "./api/client";
import { AppHeader } from "./components/AppHeader";
import { HistoryScreen } from "./features/history/HistoryScreen";
import { HomeScreen } from "./features/new-analysis/HomeScreen";
import { KeywordReviewScreen } from "./features/keyword-review/KeywordReviewScreen";
import { ProgressScreen } from "./features/progress/ProgressScreen";
import { ResultsScreen } from "./features/results/ResultsScreen";
import type { BrandProfile, JobCreated, JobStatus, KolRecord, PipelineRequest } from "./api/types";
import { clearRecentBrands, loadRecentBrands, recordRecentBrand, removeRecentBrand } from "./utils/recentBrands";
import type { RecentBrand } from "./utils/recentBrands";

interface ResultsData {
  brandId: string;
  brandProfile: BrandProfile | null;
  keywords: string[];
  kols: KolRecord[];
}

// Options from the original request, carried through both pipeline phases so the progress
// screen shows the right optional steps and the run can be recorded in history.
interface RunOptions {
  runResonance: boolean;
  hasCompetitors: boolean;
  facebookUrl: string;
}

function runOptionsOf(source: RunOptions): RunOptions {
  return {
    runResonance: source.runResonance,
    hasCompetitors: source.hasCompetitors,
    facebookUrl: source.facebookUrl,
  };
}

// A single "progress" view covers both pipeline phases — ProgressScreen decides which
// callback to fire based on the polled status.
type View =
  | { name: "home" }
  | { name: "history" }
  | ({ name: "progress"; jobId: string } & RunOptions)
  | ({
      name: "keyword-review";
      jobId: string;
      brandId: string;
      brandProfile: BrandProfile | null;
      keywords: string[];
    } & RunOptions)
  | { name: "results"; data: ResultsData }
  | { name: "loading-snapshot"; brandId: string }
  | { name: "snapshot-error"; brandId: string; message: string };

function resultsFromJobStatus(status: JobStatus): ResultsData {
  return {
    brandId: status.brand_id,
    brandProfile: status.stages.brand_profile ?? null,
    keywords: status.stages.tiktok_keywords ?? [],
    // final_kols (Phase 3, Resonance) supersedes ranked_kols when present.
    kols: status.stages.final_kols ?? status.stages.ranked_kols ?? [],
  };
}

export default function App() {
  const [view, setView] = useState<View>({ name: "home" });
  const [recentBrands, setRecentBrands] = useState<RecentBrand[]>(() => loadRecentBrands());

  function handleJobStarted(job: JobCreated, request: PipelineRequest) {
    setView({
      name: "progress",
      jobId: job.job_id,
      runResonance: request.run_resonance ?? false,
      hasCompetitors: (request.competitor_names?.length ?? 0) > 0,
      facebookUrl: request.facebook_url,
    });
  }

  function handleAwaitingApproval(status: JobStatus, run: RunOptions) {
    setView({
      name: "keyword-review",
      jobId: status.job_id,
      brandId: status.brand_id,
      brandProfile: status.stages.brand_profile ?? null,
      keywords: status.stages.tiktok_keywords ?? [],
      ...run,
    });
  }

  function handleKeywordsApproved() {
    if (view.name !== "keyword-review") return;
    setView({
      name: "progress",
      jobId: view.jobId,
      ...runOptionsOf(view),
    });
  }

  function handleProgressDone(status: JobStatus, facebookUrl: string) {
    const data = resultsFromJobStatus(status);
    if (data.brandProfile) {
      recordRecentBrand({
        brandId: data.brandId,
        facebookUrl,
        personaSnippet: data.brandProfile.brand_persona,
        lastRunAt: new Date().toISOString(),
      });
      setRecentBrands(loadRecentBrands());
    }
    setView({ name: "results", data });
  }

  async function handleOpenBrand(brandId: string) {
    setView({ name: "loading-snapshot", brandId });
    try {
      const snapshot = await getBrandSnapshot(brandId);
      setView({
        name: "results",
        data: {
          brandId: snapshot.brand_id,
          brandProfile: snapshot.brand_profile,
          keywords: snapshot.tiktok_keywords ?? [],
          // Prefer whichever stage ran furthest — each is layered on top of the last, not a replacement for it.
          kols: snapshot.kol_brand_affiliations ?? snapshot.kol_resonance ?? snapshot.kol_content_style ?? [],
        },
      });
    } catch (err) {
      setView({
        name: "snapshot-error",
        brandId,
        message: err instanceof ApiError ? err.message : "Couldn't reach the API server.",
      });
    }
  }

  function handleRemoveFromHistory(brandId: string) {
    removeRecentBrand(brandId);
    setRecentBrands(loadRecentBrands());
  }

  function handleClearHistory() {
    clearRecentBrands();
    setRecentBrands(loadRecentBrands());
  }

  function handleGoHome() {
    setView({ name: "home" });
  }

  function handleGoHistory() {
    setView({ name: "history" });
  }

  function renderContent() {
    switch (view.name) {
      case "home":
        return <HomeScreen onJobStarted={handleJobStarted} />;

      case "history":
        return (
          <HistoryScreen
            brands={recentBrands}
            onOpen={handleOpenBrand}
            onRemove={handleRemoveFromHistory}
            onClearAll={handleClearHistory}
          />
        );

      case "progress":
        return (
          <ProgressScreen
            jobId={view.jobId}
            runResonance={view.runResonance}
            hasCompetitors={view.hasCompetitors}
            onAwaitingApproval={(status) =>
              handleAwaitingApproval(status, runOptionsOf(view))
            }
            onDone={(status) => handleProgressDone(status, view.facebookUrl)}
            onRetry={handleGoHome}
          />
        );

      case "keyword-review":
        return (
          <KeywordReviewScreen
            jobId={view.jobId}
            brandId={view.brandId}
            brandProfile={view.brandProfile}
            initialKeywords={view.keywords}
            onApproved={handleKeywordsApproved}
          />
        );

      case "loading-snapshot":
        return (
          <div className="screen">
            <p>Loading {view.brandId}…</p>
          </div>
        );

      case "snapshot-error":
        return (
          <div className="screen">
            <div className="card error-card">
              <p className="error-text">
                Couldn't load {view.brandId}: {view.message}
              </p>
              <button type="button" className="btn-primary" onClick={handleGoHistory}>
                ← Back to history
              </button>
            </div>
          </div>
        );

      case "results":
        return (
          <ResultsScreen
            brandId={view.data.brandId}
            brandProfile={view.data.brandProfile}
            keywords={view.data.keywords}
            kols={view.data.kols}
            onBack={handleGoHome}
          />
        );
    }
  }

  return (
    <>
      <AppHeader
        active={view.name === "history" ? "history" : "home"}
        onNavigateHome={handleGoHome}
        onNavigateHistory={handleGoHistory}
      />
      {renderContent()}
    </>
  );
}
