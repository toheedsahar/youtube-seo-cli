"""
YouTube Data API v3 wrapper with multi-key rotation.
Auto-switches to next key when current hits quota threshold.
Includes rate limiting, exponential backoff, and circuit breaker.
"""

import re
import json
import time
import random
import logging
import httpx
from typing import Optional
from config import YOUTUBE_API_KEYS, QUOTA_SWITCH_THRESHOLD, SUGGEST_URL

logger = logging.getLogger(__name__)

# Quota costs per API method
QUOTA_COST = {
    "search.list": 100,
    "videos.list": 1,
    "channels.list": 1,
    "videoCategories.list": 1,
}

API_BASE = "https://www.googleapis.com/youtube/v3"


class RateLimiter:
    """Token bucket rate limiter with jitter."""

    def __init__(self, rate: float = 5.0):
        self._rate = rate
        self._last_call = 0.0
        self._min_interval = 1.0 / rate

    def wait(self):
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self._min_interval:
            sleep_time = self._min_interval - elapsed + random.uniform(0, 0.05)
            time.sleep(sleep_time)
        self._last_call = time.monotonic()


class YouTubeAPI:
    """YouTube Data API v3 client with automatic key rotation."""

    def __init__(self, conn):
        """
        Args:
            conn: SQLite connection (for tracking key usage via db module).
        """
        self.conn = conn
        self._client = httpx.Client(timeout=30, follow_redirects=True)
        self._suggest_limiter = RateLimiter(rate=5.0)
        self._circuit_failures = 0
        self._circuit_open_until = 0.0
        self._ensure_keys_loaded()

    def _ensure_keys_loaded(self):
        from db import add_api_key, get_all_keys
        existing = {r["key"] for r in get_all_keys(self.conn)}
        for key in YOUTUBE_API_KEYS:
            if key not in existing:
                add_api_key(self.conn, key)

    def _get_key(self) -> str:
        from db import get_active_key
        key = get_active_key(self.conn, QUOTA_SWITCH_THRESHOLD)
        if not key:
            raise RuntimeError(
                "All YouTube API keys have exceeded daily quota. "
                "Add more keys or wait until midnight PT for reset."
            )
        return key

    def _track(self, key: str, method: str):
        from db import increment_usage
        cost = QUOTA_COST.get(method, 1)
        increment_usage(self.conn, key, cost)

    def _get(self, endpoint: str, params: dict, method_name: str, _retries: int = 0) -> dict:
        MAX_RETRIES = 3

        if _retries > MAX_RETRIES:
            raise RuntimeError(f"All API retries exhausted for {endpoint}")

        # Circuit breaker check
        if self._circuit_failures >= 3:
            now = time.monotonic()
            if now < self._circuit_open_until:
                wait_remaining = self._circuit_open_until - now
                logger.warning(f"Circuit breaker open. Waiting {wait_remaining:.0f}s...")
                time.sleep(wait_remaining)
            self._circuit_failures = 0

        key = self._get_key()
        params["key"] = key
        url = f"{API_BASE}/{endpoint}"

        try:
            resp = self._client.get(url, params=params)
            self._track(key, method_name)

            if resp.status_code == 403:
                logger.warning(f"403 on key {key[:10]}... — rotating to next key")
                from db import increment_usage
                increment_usage(self.conn, key, QUOTA_SWITCH_THRESHOLD)
                clean_params = {k: v for k, v in params.items() if k != "key"}
                backoff = (2 ** _retries) + random.uniform(0, 1)
                time.sleep(backoff)
                return self._get(endpoint, clean_params, method_name, _retries=_retries + 1)

            if resp.status_code == 429:
                backoff = (2 ** _retries) * 2 + random.uniform(0, 2)
                logger.warning(f"Rate limited (429). Backing off {backoff:.1f}s...")
                time.sleep(backoff)
                clean_params = {k: v for k, v in params.items() if k != "key"}
                return self._get(endpoint, clean_params, method_name, _retries=_retries + 1)

            resp.raise_for_status()
            self._circuit_failures = 0
            return resp.json()

        except httpx.TimeoutException:
            logger.warning(f"Timeout on {endpoint}. Retry {_retries + 1}/{MAX_RETRIES}")
            clean_params = {k: v for k, v in params.items() if k != "key"}
            return self._get(endpoint, clean_params, method_name, _retries=_retries + 1)
        except httpx.HTTPStatusError:
            raise
        except RuntimeError:
            raise
        except Exception as e:
            self._circuit_failures += 1
            if self._circuit_failures >= 3:
                self._circuit_open_until = time.monotonic() + 60
                logger.error(f"Circuit breaker OPEN after 3 failures. Pausing 60s. Last error: {e}")
            raise

    # ── Search ────────────────────────────────────────────

    def search_videos(
        self,
        query: str,
        max_results: int = 25,
        order: str = "relevance",
        published_after: str = None,
        region_code: str = "US",
        video_duration: str = None,
        relevance_language: str = None,
    ) -> list[dict]:
        """
        Search YouTube videos.

        Args:
            query: Search query string.
            max_results: 1-50 results per page.
            order: relevance, date, viewCount, rating.
            published_after: ISO 8601 datetime (e.g., "2025-01-01T00:00:00Z").
            region_code: ISO 3166-1 alpha-2 country code.
            video_duration: short (<4min), medium (4-20min), long (>20min).
            relevance_language: ISO 639-1 language code for result relevance.

        Returns:
            List of video dicts with id, title, channelId, channelTitle, publishedAt, description.
        """
        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": min(max_results, 50),
            "order": order,
            "regionCode": region_code,
        }
        if published_after:
            params["publishedAfter"] = published_after
        if video_duration:
            params["videoDuration"] = video_duration
        if relevance_language:
            params["relevanceLanguage"] = relevance_language

        data = self._get("search", params, "search.list")
        results = []
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            results.append({
                "video_id": item["id"].get("videoId", ""),
                "title": snippet.get("title", ""),
                "channel_id": snippet.get("channelId", ""),
                "channel_title": snippet.get("channelTitle", ""),
                "published_at": snippet.get("publishedAt", ""),
                "description": snippet.get("description", ""),
            })
        return results

    # ── Video Details ─────────────────────────────────────

    def get_video_details(self, video_ids: list[str]) -> list[dict]:
        """
        Get detailed info for videos (views, likes, tags, duration, etc.).
        Batches in groups of 50.

        Returns list of video detail dicts.
        """
        all_results = []
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i + 50]
            params = {
                "part": "snippet,statistics,contentDetails,topicDetails",
                "id": ",".join(batch),
            }
            data = self._get("videos", params, "videos.list")
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                stats = item.get("statistics", {})
                content = item.get("contentDetails", {})
                all_results.append({
                    "video_id": item["id"],
                    "title": snippet.get("title", ""),
                    "channel_title": snippet.get("channelTitle", ""),
                    "channel_id": snippet.get("channelId", ""),
                    "description": snippet.get("description", ""),
                    "tags": snippet.get("tags", []),
                    "category_id": snippet.get("categoryId", ""),
                    "published_at": snippet.get("publishedAt", ""),
                    "views": int(stats.get("viewCount", 0)),
                    "likes": int(stats.get("likeCount", 0)),
                    "comments": int(stats.get("commentCount", 0)),
                    "duration_iso": content.get("duration", ""),
                    "duration_sec": _parse_iso_duration(content.get("duration", "")),
                })
        return all_results

    # ── Channel Details ───────────────────────────────────

    def get_channel_details(self, channel_ids: list[str]) -> list[dict]:
        """Get subscriber counts and other channel info."""
        all_results = []
        for i in range(0, len(channel_ids), 50):
            batch = channel_ids[i:i + 50]
            params = {
                "part": "snippet,statistics",
                "id": ",".join(batch),
            }
            data = self._get("channels", params, "channels.list")
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                stats = item.get("statistics", {})
                all_results.append({
                    "channel_id": item["id"],
                    "title": snippet.get("title", ""),
                    "subscribers": int(stats.get("subscriberCount", 0)),
                    "video_count": int(stats.get("videoCount", 0)),
                    "view_count": int(stats.get("viewCount", 0)),
                })
        return all_results

    # ── YouTube Suggest API (FREE — no quota) ─────────────

    def get_suggestions(self, query: str, language: str = "en") -> list[str]:
        """
        Get YouTube autocomplete suggestions. Completely free — no API quota used.
        These are REAL user search queries.
        """
        params = {
            "client": "youtube",
            "ds": "yt",
            "q": query,
            "hl": language,
        }
        try:
            self._suggest_limiter.wait()
            resp = self._client.get(SUGGEST_URL, params=params, timeout=10)
            # Response is JSONP: window.google.ac.h([...])
            text = resp.text
            start = text.index("(")
            end = text.rindex(")")
            raw = text[start + 1:end]
            data = json.loads(raw)
            # data[1] contains suggestion arrays
            suggestions = []
            if len(data) > 1:
                for item in data[1]:
                    if isinstance(item, list) and len(item) > 0:
                        suggestions.append(item[0])
                    elif isinstance(item, str):
                        suggestions.append(item)
            return suggestions
        except Exception:
            return []

    def get_expanded_suggestions(self, seed: str, language: str = "en") -> list[str]:
        """
        Expand a seed query with alphabet suffixes and question prefixes.
        Returns a deduplicated list of all suggestions.
        """
        all_suggestions = set()

        # Base suggestions
        for s in self.get_suggestions(seed, language):
            all_suggestions.add(s)

        # Alphabet expansion: "seed a", "seed b", ..., "seed z"
        for char in "abcdefghijklmnopqrstuvwxyz":
            for s in self.get_suggestions(f"{seed} {char}", language):
                all_suggestions.add(s)

        # Question prefixes
        for prefix in ["how to", "what is", "why", "best", "top", "free"]:
            for s in self.get_suggestions(f"{prefix} {seed}", language):
                all_suggestions.add(s)

        return sorted(all_suggestions)

    def close(self):
        self._client.close()


def _parse_iso_duration(iso_str: str) -> int:
    """Parse ISO 8601 duration (PT1H2M3S) to seconds."""
    if not iso_str:
        return 0
    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_str)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds
