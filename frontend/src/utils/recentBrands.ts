// Client-side-only "brand history" list. The backend has no endpoint to enumerate
// brands (only GET /api/brands/{brand_id} for a *known* id), so recency tracking lives in localStorage instead of the server.

export interface RecentBrand {
  brandId: string;
  facebookUrl: string;
  personaSnippet: string;
  lastRunAt: string; // ISO timestamp
}

const STORAGE_KEY = "kol-scout-pro:recent-brands";
const MAX_ENTRIES = 30;

function save(entries: RecentBrand[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries));
  } catch {
    // Storage full or unavailable (private browsing) — recent-brands is a convenience
    // feature, not required for the core flow, so fail silently.
  }
}

export function loadRecentBrands(): RecentBrand[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as RecentBrand[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function recordRecentBrand(entry: RecentBrand): void {
  const existing = loadRecentBrands().filter((b) => b.brandId !== entry.brandId);
  save([entry, ...existing].slice(0, MAX_ENTRIES));
}

export function removeRecentBrand(brandId: string): void {
  save(loadRecentBrands().filter((b) => b.brandId !== brandId));
}

export function clearRecentBrands(): void {
  save([]);
}
