import { useState } from "react";
import { BrandProfileCard } from "../../components/BrandProfileCard";
import { KolCard } from "./KolCard";
import type { BrandProfile, KolRecord } from "../../api/types";

interface Props {
  brandId: string;
  brandProfile: BrandProfile | null;
  keywords: string[];
  kols: KolRecord[];
  onBack: () => void;
}

// Leading =, +, -, or @ makes Excel/Sheets interpret a CSV cell as a formula (CWE-1236) —
// match_rationale is LLM text derived from scraped, in-principle-attacker-influenceable
// content, so prefix with a single quote to force it to display literally.
const FORMULA_TRIGGER_CHARS = new Set(["=", "+", "-", "@"]);

function csvCell(value: unknown): string {
  let text = String(value);
  if (FORMULA_TRIGGER_CHARS.has(text[0])) {
    text = `'${text}`;
  }
  return `"${text.replaceAll('"', '""')}"`;
}

function toCsv(kols: KolRecord[]): string {
  const header = ["username", "profile_url", "followers", "match_score", "match_rationale"];
  const rows = kols.map((k) =>
    [k.username, k.profile_url ?? "", k.followers ?? "", k.match_score, k.match_rationale ?? ""]
      .map(csvCell)
      .join(","),
  );
  return [header.join(","), ...rows].join("\n");
}

function downloadCsv(csv: string, filename: string) {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function ResultsScreen({ brandId, brandProfile, keywords, kols, onBack }: Props) {
  // Opt-in shortlist: nothing selected by default, user checks who they want to export.
  const [selected, setSelected] = useState<Set<string>>(new Set());

  function handleToggleSelect(username: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(username)) {
        next.delete(username);
      } else {
        next.add(username);
      }
      return next;
    });
  }

  const selectedKols = kols.filter((k) => selected.has(k.username));

  // Real, shortlist-grounded comparison point for each card's Reliability box ("vs this
  // shortlist's average") — not a fabricated/hardcoded industry benchmark.
  const avgEngagementRatePercent =
    kols.length > 0 ? kols.reduce((sum, k) => sum + k.avg_engagement_rate_percent, 0) / kols.length : null;

  return (
    <div className="screen">
      <div className="results-toolbar">
        <button type="button" className="btn-secondary" onClick={onBack}>
          ← New analysis
        </button>
        <h1 className="app-title">{brandId}</h1>
      </div>

      {brandProfile && <BrandProfileCard brandProfile={brandProfile} keywords={keywords} />}

      <div className="results-toolbar">
        <h2 className="section-title">KOL shortlist</h2>
        <button
          type="button"
          className="btn-secondary"
          disabled={selectedKols.length === 0}
          onClick={() => downloadCsv(toCsv(selectedKols), `${brandId}_kol_outreach_list.csv`)}
        >
          Export selected ({selectedKols.length})
        </button>
      </div>

      {kols.length === 0 ? (
        <div className="card empty-state">
          <p>
            No trending Thailand-signaled TikTok creators matched these keywords. Try lowering the
            minimum likes or widening the date range in Advanced options.
          </p>
        </div>
      ) : (
        <>
          <p className="field-hint">
            Check the creators you want to keep, then export — nothing is sent anywhere until you do.
          </p>
          <div className="kol-grid">
            {kols.map((kol, i) => (
              <KolCard
                key={kol.username}
                kol={kol}
                rank={i + 1}
                selected={selected.has(kol.username)}
                onToggleSelect={handleToggleSelect}
                avgEngagementRatePercent={avgEngagementRatePercent}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
