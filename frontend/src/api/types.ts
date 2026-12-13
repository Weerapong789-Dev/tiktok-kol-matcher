// Mirrors backend/kol_matcher/api/schemas.py and the KOL record shape produced by
// backend/kol_matcher/matching/.

export const DATE_FILTERS = [
  "ALL_TIME",
  "PAST_24_HOURS",
  "PAST_WEEK",
  "PAST_MONTH",
  "LAST_3_MONTHS",
  "LAST_6_MONTHS",
] as const;
export type DateFilter = (typeof DATE_FILTERS)[number];

export type JobStatusValue = "queued" | "running" | "awaiting_approval" | "done" | "failed";

export interface PipelineRequest {
  facebook_url: string;
  facebook_posts_limit?: number;
  tiktok_top_n?: number;
  tiktok_min_likes?: number;
  tiktok_date_filter?: DateFilter;
  run_resonance?: boolean;
  resonance_top_n?: number;
  competitor_names?: string[];
  use_cache?: boolean;
  // 4 Rs thresholds (0-1) — every KOL always gets meets_*_threshold badges; setting
  // filter_below_threshold=true additionally drops KOLs that fail them from the results.
  relevance_threshold?: number;
  reliability_threshold?: number;
  reach_threshold?: number;
  resonance_threshold?: number;
  filter_below_threshold?: boolean;
}

export interface JobCreated {
  job_id: string;
  status: JobStatusValue;
  brand_id: string;
}

// Body for POST /api/jobs/{job_id}/approve-keywords — the human-in-the-loop gate
// between Phase A (Facebook scrape -> brand profile -> TikTok keywords) and Phase B
// (TikTok search + 4 Rs matching). keywords replaces the AI-suggested list outright.
export interface KeywordApprovalRequest {
  keywords: string[];
}

export interface TargetAudience {
  age_range: string;
  gender: string;
  interests: string[];
}

export interface BrandProfile {
  brand_persona: string;
  target_audience: TargetAudience;
  topics_keywords: string[];
}

// One creator, at whatever phase(s) have run — see backend/kol_matcher/matching/ (rank_kols /
// score_content_style / score_resonance). Fields added by Phase 2/3 are optional since a
// job that skipped Resonance (or a snapshot read before Phase 2 ran) won't have them.
export interface KolRecord {
  username: string;
  nickname: string | null;
  profile_url: string | null;
  followers: number | null;
  verified: boolean;
  bio: string;
  thailand_signals: string[];

  relevance_score: number;
  consistency_score: number;
  content_style_score?: number;
  relevance_r: number;
  meets_relevance_threshold: boolean;

  avg_engagement_rate_percent: number;
  reliability_r: number;
  meets_reliability_threshold: boolean;

  median_views: number;
  viral_hit_rate: number;
  reach_r: number;
  meets_reach_threshold: boolean;

  resonance_score?: number;
  resonance_notes?: string;
  // Only present once Phase 3 (Resonance) has run — see resonance_score above.
  meets_resonance_threshold?: boolean;

  // Brand-affiliation check (competitor exclusivity + genuine-reviewer signals) — only
  // present when the request included competitor_names. Not a 4 Rs score: informational
  // tags for a marketer's own judgment call, never affects match_score.
  competitor_connected?: boolean;
  connected_competitor_name?: string;
  genuine_reviewer?: boolean;
  affiliation_rationale?: string;

  match_score: number;
  content_style_summary?: string;
  match_rationale?: string;

  sample_video_urls: string[];
  sample_cover_urls: string[];
  sample_captions: string[];
  video_count_sampled: number;
}

export interface JobStages {
  facebook_page?: unknown;
  facebook_posts?: unknown;
  brand_profile?: BrandProfile;
  tiktok_keywords?: string[];
  ranked_kols?: KolRecord[];
  final_kols?: KolRecord[];
}

export interface JobStatus {
  job_id: string;
  brand_id: string;
  status: JobStatusValue;
  stage: string | null;
  error: string | null;
  stages: JobStages;
}

// Note: key names differ from JobStatus.stages (tiktok_trending vs ranked_kols/
// final_kols, kol_content_style/kol_resonance vs inline fields) — this is the
// read-only "whatever's cached" view, not the same shape as job progress.
export interface BrandSnapshot {
  brand_id: string;
  facebook_page: unknown | null;
  facebook_posts: unknown | null;
  brand_profile: BrandProfile | null;
  tiktok_keywords: string[] | null;
  tiktok_trending: unknown[] | null;
  kol_content_style: KolRecord[] | null;
  kol_resonance: KolRecord[] | null;
  kol_brand_affiliations: KolRecord[] | null;
}
