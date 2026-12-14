"""
YouTube Rank Tracker.
Checks where a video ranks for given keywords in YouTube search results.
"""

import logging
from typing import Optional

from seo.api import YouTubeAPI
from db import save_rank, get_rank_history

logger = logging.getLogger(__name__)


def track_ranking(
    api: YouTubeAPI,
    conn,
    video_id: str,
    keywords: list[str],
    search_depth: int = 50,
) -> dict:
    """
    Check where a video ranks for each keyword in YouTube search.

    Args:
        api: YouTubeAPI instance.
        conn: SQLite connection.
        video_id: The YouTube video ID to track.
        keywords: List of keywords to check rankings for.
        search_depth: How many results to search through (max 50 per API call).

    Returns dict with per-keyword positions, history, and summary.
    """
    results = []
    found_count = 0

    for keyword in keywords:
        position = _find_video_position(api, video_id, keyword, search_depth)

        # Save to rank_history table
        save_rank(conn, video_id, keyword, position, search_depth)

        # Get historical data for this keyword
        history = get_rank_history(conn, video_id, keyword, limit=10)
        positions_over_time = [
            {"position": h["position"], "checked_at": h["checked_at"]}
            for h in history
        ]

        # Calculate trend
        trend = _calculate_trend(positions_over_time)

        result = {
            "keyword": keyword,
            "position": position,
            "found": position is not None,
            "search_depth": search_depth,
            "trend": trend,
            "history": positions_over_time,
        }
        results.append(result)

        if position is not None:
            found_count += 1

    # Summary
    ranked_keywords = [r for r in results if r["found"]]
    avg_position = None
    if ranked_keywords:
        avg_position = sum(r["position"] for r in ranked_keywords) / len(ranked_keywords)

    return {
        "video_id": video_id,
        "keywords_checked": len(keywords),
        "keywords_found": found_count,
        "average_position": round(avg_position, 1) if avg_position else None,
        "results": results,
        "summary": _build_summary(results, video_id),
    }


def _find_video_position(
    api: YouTubeAPI, video_id: str, keyword: str, depth: int = 50
) -> Optional[int]:
    """Search YouTube for a keyword and find where the video ranks (1-based)."""
    try:
        search_results = api.search_videos(
            query=keyword,
            max_results=min(depth, 50),
            order="relevance",
        )

        for i, result in enumerate(search_results):
            if result.get("video_id") == video_id:
                return i + 1  # 1-based position

        return None  # Not found in top N results

    except Exception as e:
        logger.warning(f"Rank check error for '{keyword}': {e}")
        return None


def _calculate_trend(history: list[dict]) -> str:
    """Determine if ranking is improving, declining, or stable."""
    positions = [h["position"] for h in history if h["position"] is not None]
    if len(positions) < 2:
        return "new"

    recent = positions[0]  # Most recent
    previous = positions[1]  # Previous check

    if recent < previous:
        return "improving"
    elif recent > previous:
        return "declining"
    return "stable"


def _build_summary(results: list[dict], video_id: str) -> str:
    ranked = [r for r in results if r["found"]]
    not_ranked = [r for r in results if not r["found"]]

    parts = []
    if ranked:
        top = min(ranked, key=lambda r: r["position"])
        parts.append(
            f"Best ranking: #{top['position']} for \"{top['keyword']}\""
        )
        if len(ranked) > 1:
            positions_str = ", ".join(
                f"\"{r['keyword']}\" (#{r['position']})" for r in ranked
            )
            parts.append(f"Found in: {positions_str}")

    if not_ranked:
        kws = ", ".join(f"\"{r['keyword']}\"" for r in not_ranked)
        parts.append(f"Not found in top results for: {kws}")

    improving = [r for r in ranked if r["trend"] == "improving"]
    if improving:
        parts.append(
            f"Improving: {', '.join(r['keyword'] for r in improving)}"
        )

    if not parts:
        return "Video not found in search results for any checked keyword."

    return " | ".join(parts)
