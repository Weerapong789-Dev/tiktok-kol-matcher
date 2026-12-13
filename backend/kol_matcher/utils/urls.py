"""Derive a filesystem/cache-safe brand ID from a Facebook page URL."""

from urllib.parse import urlparse


def brand_id_from_url(url: str) -> str:
    """The page slug: the last non-empty path segment, ignoring query string/fragment.
    E.g. https://www.facebook.com/ExampleBrand/?ref=... -> "ExampleBrand".

    Without stripping the query string first, a non-canonical URL (e.g. one that
    resolves to a Facebook search link like ".../?q=some+search+terms") would use the
    raw query string as the brand_id/cache directory name instead of a real page slug.
    """
    segments = [s for s in urlparse(url).path.split("/") if s]
    return segments[-1] if segments else url.rstrip("/").split("/")[-1]
