import { useState } from "react";
import { FourRsBar } from "../../components/FourRsBar";
import type { KolRecord } from "../../api/types";
import { formatCompactNumber, formatPercent, followerTier } from "../../utils/format";

interface Props {
  kol: KolRecord;
  rank: number;
  selected: boolean;
  onToggleSelect: (username: string) => void;
  // Shortlist average engagement rate, for Reliability's "vs this shortlist" comparison.
  avgEngagementRatePercent: number | null;
}

export function KolCard({ kol, rank, selected, onToggleSelect, avgEngagementRatePercent }: Props) {
  const [expanded, setExpanded] = useState(false);
  const tier = followerTier(kol.followers);
  const vsShortlistAvgPp =
    avgEngagementRatePercent != null ? kol.avg_engagement_rate_percent - avgEngagementRatePercent : null;

  return (
    <article className={`kol-card ${selected ? "is-selected" : ""}`}>
      <header className="kol-card-header">
        <input
          type="checkbox"
          className="kol-select"
          checked={selected}
          onChange={() => onToggleSelect(kol.username)}
          aria-label={`Add ${kol.username} to shortlist`}
        />
        <span className="kol-avatar" aria-hidden="true">
          {kol.username.charAt(0).toUpperCase()}
        </span>
        <span className="kol-rank">#{rank}</span>
        <div className="kol-identity">
          <span className="kol-username">
            {kol.nickname || kol.username}
            {kol.verified && <span title="Verified on TikTok"> ✓</span>}
          </span>
          <span className="kol-handle">@{kol.username}</span>
        </div>
        <button
          type="button"
          className="kol-expand-toggle"
          onClick={() => setExpanded((v) => !v)}
          aria-expanded={expanded}
          aria-label={expanded ? "Collapse breakdown" : "Expand breakdown"}
        >
          <span className="kol-match-score">{formatPercent(kol.match_score)}</span>
          <span className="kol-match-label">Match {expanded ? "▾" : "▸"}</span>
        </button>
      </header>

      <div className="kol-meta-row">
        <span className="kol-followers">{formatCompactNumber(kol.followers)} followers</span>
        {tier && <span className="chip chip-tier">{tier}</span>}
        {kol.thailand_signals.length > 0 && (
          <span className="thailand-signal" title={`Signal: ${kol.thailand_signals.join(", ")}`}>
            🇹🇭 TH signal
          </span>
        )}
      </div>

      {(kol.competitor_connected || kol.genuine_reviewer) && (
        <div className="affiliation-badges">
          {kol.competitor_connected && (
            <span
              className="badge badge-competitor"
              title={kol.affiliation_rationale || "Likely tied to a competitor brand"}
            >
              🔴 Competitor Connect
              {kol.connected_competitor_name && ` · ${kol.connected_competitor_name}`}
            </span>
          )}
          {kol.genuine_reviewer && (
            <span
              className="badge badge-genuine"
              title={kol.affiliation_rationale || "Shows organic, balanced review behavior"}
            >
              🟢 Genuine Reviewer
            </span>
          )}
        </div>
      )}

      <FourRsBar
        relevanceR={kol.relevance_r}
        reliabilityR={kol.reliability_r}
        reachR={kol.reach_r}
        resonanceScore={kol.resonance_score}
        meetsRelevanceThreshold={kol.meets_relevance_threshold}
        meetsReliabilityThreshold={kol.meets_reliability_threshold}
        meetsReachThreshold={kol.meets_reach_threshold}
        meetsResonanceThreshold={kol.meets_resonance_threshold}
      />

      <button type="button" className="kol-expand-hint" onClick={() => setExpanded((v) => !v)}>
        {expanded ? "▾ Hide breakdown" : "▸ Click to reveal the deep-dive breakdown"}
      </button>

      {expanded && (
        <div className="kol-expanded">
          {kol.match_rationale && (
            <div className="kol-rationale">
              <div className="kol-rationale-label">✨ Match rationale</div>
              <p>{kol.match_rationale}</p>
            </div>
          )}

          <div className="kol-detail-grid">
            <div className="kol-detail-box">
              <div className="kol-detail-box-label">🎯 Relevance</div>
              <div className="kol-detail-box-value">{formatPercent(kol.relevance_r)}</div>
              <p className="kol-detail-box-text">
                {formatPercent(kol.consistency_score)} on-topic consistency
                {kol.content_style_summary && <> · {kol.content_style_summary}</>}
              </p>
            </div>

            <div className="kol-detail-box">
              <div className="kol-detail-box-label">🛡️ Reliability</div>
              <div className="kol-detail-box-value">
                {kol.avg_engagement_rate_percent.toFixed(2)}%
                {kol.meets_reliability_threshold && <span className="badge-reliable"> ✓ reliable</span>}
              </div>
              <p className="kol-detail-box-text">
                {vsShortlistAvgPp != null
                  ? `${vsShortlistAvgPp >= 0 ? "+" : ""}${vsShortlistAvgPp.toFixed(1)}pp vs this shortlist's average engagement rate`
                  : "engagement rate"}
              </p>
            </div>

            <div className="kol-detail-box">
              <div className="kol-detail-box-label">📈 Reach &amp; Retention</div>
              <div className="kol-detail-box-value">{formatCompactNumber(kol.median_views)}</div>
              <p className="kol-detail-box-text">
                median views · {formatPercent(kol.viral_hit_rate)} of {kol.video_count_sampled} sampled video(s)
                go viral
              </p>
            </div>

            <div className="kol-detail-box">
              <div className="kol-detail-box-label">💬 Resonance</div>
              {kol.resonance_notes ? (
                <p className="kol-detail-box-text">{kol.resonance_notes}</p>
              ) : (
                <p className="kol-detail-box-text kol-detail-box-muted">Not scored</p>
              )}
            </div>
          </div>

          {kol.bio && (
            <p className="kol-detail">
              <strong>Bio:</strong> {kol.bio}
            </p>
          )}

          {kol.sample_captions.length > 0 && (
            <ul className="modal-caption-list">
              {kol.sample_captions.map((caption) => (
                <li key={caption}>{caption}</li>
              ))}
            </ul>
          )}

          {kol.sample_cover_urls.length > 0 && (
            <div className="kol-thumbnails">
              {kol.sample_cover_urls.map((cover, i) => {
                const link = kol.sample_video_urls[i] ?? kol.sample_video_urls[0];
                return (
                  <a key={cover} href={link} target="_blank" rel="noreferrer">
                    <img src={cover} alt={`Sample video from ${kol.username}`} loading="lazy" />
                  </a>
                );
              })}
            </div>
          )}
        </div>
      )}

      <footer className="kol-card-footer">
        {kol.profile_url && (
          <a className="btn-outreach" href={kol.profile_url} target="_blank" rel="noreferrer">
            Open on TikTok ↗
          </a>
        )}
      </footer>
    </article>
  );
}
