import { formatPercent } from "../utils/format";

interface Props {
  relevanceR: number;
  reliabilityR: number;
  reachR: number;
  resonanceScore?: number;
  meetsRelevanceThreshold?: boolean;
  meetsReliabilityThreshold?: boolean;
  meetsReachThreshold?: boolean;
  meetsResonanceThreshold?: boolean;
  compact?: boolean;
}

export const SEGMENTS: { key: "relevance" | "reliability" | "reach" | "resonance"; label: string }[] = [
  { key: "relevance", label: "Relevance" },
  { key: "reliability", label: "Reliability" },
  { key: "reach", label: "Reach & Retentiveness" },
  { key: "resonance", label: "Resonance" },
];

export function FourRsBar({
  relevanceR,
  reliabilityR,
  reachR,
  resonanceScore,
  meetsRelevanceThreshold,
  meetsReliabilityThreshold,
  meetsReachThreshold,
  meetsResonanceThreshold,
  compact,
}: Props) {
  const values: Record<(typeof SEGMENTS)[number]["key"], number | undefined> = {
    relevance: relevanceR,
    reliability: reliabilityR,
    reach: reachR,
    resonance: resonanceScore,
  };
  // undefined = no badge to render (not scored yet, or caller didn't pass a threshold).
  const meetsThreshold: Record<(typeof SEGMENTS)[number]["key"], boolean | undefined> = {
    relevance: meetsRelevanceThreshold,
    reliability: meetsReliabilityThreshold,
    reach: meetsReachThreshold,
    resonance: meetsResonanceThreshold,
  };

  return (
    <div className={`four-rs ${compact ? "four-rs-compact" : ""}`}>
      {SEGMENTS.map(({ key, label }) => {
        const value = values[key];
        const scored = value != null;
        const meets = meetsThreshold[key];
        return (
          <div key={key} className={`four-rs-segment four-rs-${key} ${scored ? "" : "is-unscored"}`}>
            <div className="four-rs-track">
              <div className="four-rs-fill" style={{ width: `${scored ? Math.round(value * 100) : 0}%` }} />
            </div>
            {!compact && (
              <span className="four-rs-label">
                {label}: {scored ? formatPercent(value) : "not scored"}
                {scored && meets != null && (
                  <span
                    className={`four-rs-threshold-badge ${meets ? "is-pass" : "is-fail"}`}
                    title={meets ? "Meets threshold" : "Below threshold"}
                  >
                    {meets ? " ✓" : " ✗"}
                  </span>
                )}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
