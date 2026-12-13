import type { BrandProfile } from "../api/types";

interface Props {
  brandProfile: BrandProfile;
  keywords: string[];
}

export function BrandProfileCard({ brandProfile, keywords }: Props) {
  const { target_audience: audience } = brandProfile;

  return (
    <div className="card">
      <h2 className="section-title">Brand profile</h2>
      <p className="brand-persona">{brandProfile.brand_persona}</p>

      <div className="chip-group">
        {audience.age_range && <span className="chip">Age: {audience.age_range}</span>}
        {audience.gender && <span className="chip">Gender: {audience.gender}</span>}
        {audience.interests.map((interest) => (
          <span className="chip" key={interest}>
            {interest}
          </span>
        ))}
      </div>

      {keywords.length > 0 && (
        <>
          <p className="field-hint">TikTok search keywords used for this run:</p>
          <div className="chip-group">
            {keywords.map((kw) => (
              <span className="chip chip-keyword" key={kw}>
                {kw}
              </span>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
