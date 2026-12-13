import { useState } from "react";
import type { FormEvent } from "react";
import { ApiError, startPipeline } from "../../api/client";
import { DATE_FILTERS } from "../../api/types";
import type { DateFilter, JobCreated, PipelineRequest } from "../../api/types";

interface Props {
  onJobStarted: (job: JobCreated, request: PipelineRequest) => void;
}

export function NewAnalysisForm({ onJobStarted }: Props) {
  const [facebookUrl, setFacebookUrl] = useState("");
  const [runResonance, setRunResonance] = useState(false);
  const [competitorNamesInput, setCompetitorNamesInput] = useState("");
  const [useCache, setUseCache] = useState(true);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const [facebookPostsLimit, setFacebookPostsLimit] = useState(30);
  const [tiktokTopN, setTiktokTopN] = useState(10);
  const [tiktokMinLikes, setTiktokMinLikes] = useState(10000);
  const [tiktokDateFilter, setTiktokDateFilter] = useState<DateFilter>("LAST_3_MONTHS");
  const [resonanceTopN, setResonanceTopN] = useState(5);

  // 4 Rs thresholds — defaults mirror config/matching_config.yaml. Every KOL always gets
  // meets_*_threshold badges; filterBelowThreshold additionally drops anyone failing them.
  const [relevanceThreshold, setRelevanceThreshold] = useState(0.3);
  const [reliabilityThreshold, setReliabilityThreshold] = useState(0.6);
  const [reachThreshold, setReachThreshold] = useState(0.3);
  const [resonanceThreshold, setResonanceThreshold] = useState(0.2);
  const [filterBelowThreshold, setFilterBelowThreshold] = useState(false);

  // Phase 3 only runs (and resonance_top_n only matters) when one of these is set.
  const resonancePhaseEnabled = runResonance || !!competitorNamesInput.trim();

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!facebookUrl.trim()) return;

    setSubmitting(true);
    setError(null);

    const competitorNames = competitorNamesInput
      .split(",")
      .map((name) => name.trim())
      .filter(Boolean);

    const payload: PipelineRequest = {
      facebook_url: facebookUrl.trim(),
      facebook_posts_limit: facebookPostsLimit,
      tiktok_top_n: tiktokTopN,
      tiktok_min_likes: tiktokMinLikes,
      tiktok_date_filter: tiktokDateFilter,
      run_resonance: runResonance,
      resonance_top_n: resonanceTopN,
      competitor_names: competitorNames,
      use_cache: useCache,
      relevance_threshold: relevanceThreshold,
      reliability_threshold: reliabilityThreshold,
      reach_threshold: reachThreshold,
      resonance_threshold: resonanceThreshold,
      filter_below_threshold: filterBelowThreshold,
    };

    try {
      const job = await startPipeline(payload);
      onJobStarted(job, payload);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `Couldn't start the analysis: ${err.message}`
          : "Couldn't reach the API server. Is it running?",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="card form" onSubmit={handleSubmit}>
      <label className="field">
        <span className="field-label">Facebook page URL</span>
        <input
          type="url"
          required
          placeholder="https://www.facebook.com/YourBrandPage"
          value={facebookUrl}
          onChange={(e) => setFacebookUrl(e.target.value)}
        />
      </label>

      <label className="field field-toggle">
        <input type="checkbox" checked={runResonance} onChange={(e) => setRunResonance(e.target.checked)} />
        <span>
          <span className="field-label">Also score Resonance (comments)</span>
          <span className="field-hint">
            Slower — reads real comments to check purchase intent, not just compliments.
          </span>
        </span>
      </label>

      <label className="field">
        <span className="field-label">Competitor brand names (optional)</span>
        <input
          type="text"
          placeholder="e.g. Competitor A, Competitor B"
          value={competitorNamesInput}
          onChange={(e) => setCompetitorNamesInput(e.target.value)}
        />
        <span className="field-hint">
          Comma-separated. Tags each shortlisted creator as competitor-connected (skip
          them — saves a marketer's time) or a genuine reviewer, based on their recent
          post history.
        </span>
      </label>

      <label className="field field-toggle">
        <input type="checkbox" checked={useCache} onChange={(e) => setUseCache(e.target.checked)} />
        <span>
          <span className="field-label">Use cached results if available</span>
          <span className="field-hint">Skip re-scraping if this brand has been analyzed before.</span>
        </span>
      </label>

      <button
        type="button"
        className="disclosure-toggle"
        onClick={() => setAdvancedOpen((v) => !v)}
        aria-expanded={advancedOpen}
      >
        {advancedOpen ? "▾" : "▸"} Advanced options
      </button>

      {advancedOpen && (
        <div className="advanced-section">
          <div className="advanced-grid">
            <label className="field">
              <span className="field-label">Facebook posts to analyze</span>
              <input
                type="number"
                min={1}
                max={200}
                value={facebookPostsLimit}
                onChange={(e) => setFacebookPostsLimit(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span className="field-label">Trending: min likes</span>
              <input
                type="number"
                min={0}
                value={tiktokMinLikes}
                onChange={(e) => setTiktokMinLikes(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span className="field-label">Trending: posted within</span>
              <select value={tiktokDateFilter} onChange={(e) => setTiktokDateFilter(e.target.value as DateFilter)}>
                {DATE_FILTERS.map((f) => (
                  <option key={f} value={f}>
                    {f.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Shortlist size (top N)</span>
              <input
                type="number"
                min={1}
                max={50}
                value={tiktokTopN}
                onChange={(e) => setTiktokTopN(Number(e.target.value))}
              />
              <span className="field-hint">TikTok pull per keyword scales 2× with this (15–40 range)</span>
            </label>
            <label className="field">
              <span className="field-label">Final shortlist size</span>
              <input
                type="number"
                min={1}
                max={20}
                value={resonanceTopN}
                onChange={(e) => setResonanceTopN(Number(e.target.value))}
                disabled={!resonancePhaseEnabled}
              />
              <span className="field-hint">
                {resonancePhaseEnabled
                  ? "Resonance + affiliation check sample size"
                  : "Turn on Resonance or add competitor names to use this"}
              </span>
            </label>
          </div>

          <div className="advanced-subheading">4 Rs thresholds</div>
          <div className="advanced-grid">
            <label className="field">
              <span className="field-label">Relevance</span>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={relevanceThreshold}
                onChange={(e) => setRelevanceThreshold(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span className="field-label">Reliability</span>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={reliabilityThreshold}
                onChange={(e) => setReliabilityThreshold(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span className="field-label">Retentiveness</span>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={reachThreshold}
                onChange={(e) => setReachThreshold(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span className="field-label">Resonance</span>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={resonanceThreshold}
                onChange={(e) => setResonanceThreshold(Number(e.target.value))}
                disabled={!runResonance}
              />
            </label>
          </div>

          <label className="field field-toggle">
            <input
              type="checkbox"
              checked={filterBelowThreshold}
              onChange={(e) => setFilterBelowThreshold(e.target.checked)}
            />
            <span>
              <span className="field-label">Filter out KOLs below threshold</span>
              <span className="field-hint">
                Off (default): every KOL is shown with pass/fail badges per R. On: KOLs
                that fail a threshold are dropped from the results entirely.
              </span>
            </span>
          </label>
        </div>
      )}

      {error && <p className="error-text">{error}</p>}

      <button type="submit" className="btn-primary" disabled={submitting}>
        {submitting ? "Starting…" : "Find KOLs"}
      </button>
    </form>
  );
}
