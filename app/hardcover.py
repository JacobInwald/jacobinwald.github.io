"""Reading stats from the Hardcover.app GraphQL API, with a bundled offline snapshot."""

import json
import time
import urllib.request
from typing import Any

from app.config import HARDCOVER_API_KEY, HARDCOVER_USERNAME

API_URL = "https://api.hardcover.app/v1/graphql"
# Kept tight so page loads never hang on a slow network
REQUEST_TIMEOUT_SECONDS = 1.8
CACHE_TTL_SECONDS = 600.0

STATUS_CURRENTLY_READING = 2
STATUS_READ = 3
MAX_RECENT_READS = 6

QUERY = """
query GetMyReadingData {
  me {
    username
  }
  user_books(order_by: {updated_at: desc}) {
    status_id
    rating
    book {
      title
      pages
    }
  }
}
"""

# Shown when no API key is configured or the API is unavailable
FALLBACK_STATS: dict[str, Any] = {
    "username": HARDCOVER_USERNAME,
    "books_read_count": 28,
    "pages_read_count": 12450,
    "avg_rating": "4.1",
    "currently_reading": [{"title": "Words Are My Matter", "pages": 316}],
    "recent_reads": [
        {"title": "Piranesi", "pages": 245, "rating": "4.0"},
        {"title": "The Left Hand of Darkness", "pages": 304, "rating": "4.5"},
        {"title": "Jonathan Strange & Mr Norrell", "pages": 1006, "rating": "4.0"},
        {"title": "Brisingr", "pages": 790, "rating": "5.0"},
        {"title": "The Strength of the Few", "pages": 723, "rating": "3.5"},
    ],
}

_cache: dict[str, Any] | None = None
_cache_time: float = 0.0


def fetch_hardcover_stats() -> dict[str, Any]:
    """Return reading stats, cached in memory for CACHE_TTL_SECONDS."""
    global _cache, _cache_time

    now = time.time()
    if _cache is None or now - _cache_time >= CACHE_TTL_SECONDS:
        _cache = _load_stats()
        _cache_time = now
    return _cache


def _load_stats() -> dict[str, Any]:
    token = HARDCOVER_API_KEY.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    stats = None
    if token:
        try:
            stats = _parse_stats(_query_api(token))
        except Exception as err:  # the page must render whatever the API does
            print(f"Hardcover API unavailable, using bundled snapshot: {type(err).__name__}")

    return {**(stats or FALLBACK_STATS), "is_live": bool(stats)}


def _query_api(token: str) -> dict[str, Any]:
    request = urllib.request.Request(
        API_URL,
        data=json.dumps({"query": QUERY}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "FastAPI-Hardcover-Client/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        data = json.loads(response.read().decode("utf-8")).get("data")
    return data if isinstance(data, dict) else {}


def _parse_stats(data: dict[str, Any]) -> dict[str, Any] | None:
    """Summarise the API response, or return None if it holds no books."""
    user_books = data.get("user_books")
    if not user_books:
        return None

    me = data.get("me") or [{}]
    read = [b for b in user_books if b.get("status_id") == STATUS_READ]
    reading = [b for b in user_books if b.get("status_id") == STATUS_CURRENTLY_READING]
    ratings = [float(b["rating"]) for b in read if b.get("rating") is not None]

    return {
        "username": me[0].get("username") or HARDCOVER_USERNAME,
        "books_read_count": len(read),
        "pages_read_count": sum(_book_summary(b)["pages"] or 0 for b in read),
        "avg_rating": (
            str(round(sum(ratings) / len(ratings), 1)) if ratings else FALLBACK_STATS["avg_rating"]
        ),
        "currently_reading": (
            [_book_summary(b) for b in reading] or FALLBACK_STATS["currently_reading"]
        ),
        "recent_reads": (
            [
                {
                    **_book_summary(b),
                    "rating": str(b["rating"]) if b.get("rating") is not None else "N/A",
                }
                for b in read[:MAX_RECENT_READS]
            ]
            or FALLBACK_STATS["recent_reads"]
        ),
    }


def _book_summary(user_book: dict[str, Any]) -> dict[str, Any]:
    book = user_book.get("book") or {}
    return {"title": book.get("title", "Unknown Title"), "pages": book.get("pages", 0)}
