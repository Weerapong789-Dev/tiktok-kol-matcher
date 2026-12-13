export function formatCompactNumber(n: number | null | undefined): string {
  if (n == null) return "—";
  return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

export function formatPercent(fraction: number | null | undefined): string {
  if (fraction == null) return "—";
  return `${Math.round(fraction * 100)}%`;
}

// Standard influencer-marketing follower tiers — informational only, doesn't affect
// ranking/match_score (that's driven by the 4 Rs, not follower count).
export function followerTier(followers: number | null | undefined): string | null {
  if (followers == null) return null;
  if (followers < 10_000) return "Nano";
  if (followers < 100_000) return "Micro";
  if (followers < 500_000) return "Mid-tier";
  if (followers < 1_000_000) return "Macro";
  return "Mega";
}
