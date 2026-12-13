import { useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { BrandProfileCard } from "../../components/BrandProfileCard";
import { ApiError, approveKeywords } from "../../api/client";
import type { BrandProfile } from "../../api/types";

interface Props {
  jobId: string;
  brandId: string;
  brandProfile: BrandProfile | null;
  initialKeywords: string[];
  onApproved: () => void;
}

export function KeywordReviewScreen({ jobId, brandId, brandProfile, initialKeywords, onApproved }: Props) {
  const [keywords, setKeywords] = useState<string[]>(initialKeywords);
  const [newKeyword, setNewKeyword] = useState("");
  const [addHint, setAddHint] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addKeyword() {
    const trimmed = newKeyword.trim();
    if (!trimmed) {
      setAddHint("Type something first.");
      return;
    }
    if (keywords.includes(trimmed)) {
      setAddHint(`"${trimmed}" is already in the list.`);
      return;
    }
    setKeywords((prev) => [...prev, trimmed]);
    setNewKeyword("");
    setAddHint(null);
  }

  function removeKeyword(kw: string) {
    setKeywords((prev) => prev.filter((k) => k !== kw));
  }

  function handleAddKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addKeyword();
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (keywords.length === 0) return;

    setSubmitting(true);
    setError(null);
    try {
      await approveKeywords(jobId, { keywords });
      onApproved();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `Couldn't start the TikTok search: ${err.message}`
          : "Couldn't reach the API server. Is it running?",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="screen">
      <h1 className="app-title">{brandId}</h1>
      <p className="app-subtitle">
        Review the brand profile and TikTok search keywords Claude suggested below before searching
        TikTok — add, remove, or edit anything to match your current campaign strategy.
      </p>

      {brandProfile && <BrandProfileCard brandProfile={brandProfile} keywords={[]} />}

      <form className="card" onSubmit={handleSubmit}>
        <h2 className="section-title">TikTok search keywords</h2>

        <div className="chip-group editable-chip-group">
          {keywords.length === 0 && <p className="field-hint">No keywords yet — add at least one below.</p>}
          {keywords.map((kw) => (
            <span className="chip chip-keyword chip-removable" key={kw}>
              {kw}
              <button
                type="button"
                className="chip-remove"
                onClick={() => removeKeyword(kw)}
                aria-label={`Remove ${kw}`}
              >
                ✕
              </button>
            </span>
          ))}
        </div>

        <label className="field">
          <span className="field-label">Add a keyword or hashtag</span>
          <div className="add-keyword-row">
            <input
              type="text"
              placeholder="e.g. เซรั่มลดสิว"
              value={newKeyword}
              onChange={(e) => {
                setNewKeyword(e.target.value);
                setAddHint(null);
              }}
              onKeyDown={handleAddKeyDown}
            />
            <button type="button" className="btn-secondary" onClick={addKeyword}>
              Add
            </button>
          </div>
          <span className={addHint ? "error-text" : "field-hint"}>
            {addHint ?? "Press Enter or comma to add, or click Add."}
          </span>
        </label>

        {error && <p className="error-text">{error}</p>}

        <button type="submit" className="btn-primary" disabled={submitting || keywords.length === 0}>
          {submitting ? "Starting TikTok search…" : "Approve & Search TikTok"}
        </button>
      </form>
    </div>
  );
}
