import type { RecentBrand } from "../../utils/recentBrands";

interface Props {
  brands: RecentBrand[];
  onOpen: (brandId: string) => void;
  onRemove: (brandId: string) => void;
  onClearAll: () => void;
}

export function HistoryScreen({ brands, onOpen, onRemove, onClearAll }: Props) {
  return (
    <div className="screen">
      <div className="results-toolbar">
        <h1 className="app-title">History</h1>
        {brands.length > 0 && (
          <button type="button" className="btn-secondary" onClick={onClearAll}>
            Clear all
          </button>
        )}
      </div>

      {brands.length === 0 ? (
        <div className="card empty-state">
          <p>
            No analyses yet. Run one from New analysis — every completed brand shows up here so you can
            reopen it without re-running the pipeline.
          </p>
        </div>
      ) : (
        <ul className="history-list">
          {brands.map((b) => (
            <li key={b.brandId} className="card history-item">
              <button type="button" className="history-item-main" onClick={() => onOpen(b.brandId)}>
                <span className="history-item-brand">{b.brandId}</span>
                <span className="history-item-persona">{b.personaSnippet}</span>
                {b.facebookUrl && <span className="history-item-url">{b.facebookUrl}</span>}
                <span className="history-item-date">{new Date(b.lastRunAt).toLocaleString()}</span>
              </button>
              <button
                type="button"
                className="history-item-remove"
                title="Remove from history"
                onClick={() => onRemove(b.brandId)}
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
