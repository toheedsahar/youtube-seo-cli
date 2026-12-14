"""
Competition Analysis Engine.
Analyzes top-ranking videos for a keyword to determine difficulty and find gaps.
"""

import re
from datetime import datetime, timezone
from typing import Optional

from seo.api import YouTubeAPI
from db import cache_video


def analyze_competition(
    api: YouTubeAPI,
    conn,
    keyword: str,
    max_results: int = 20,
    language: str = "en",
) -> dict:
    """
    Comprehensive competition analysis for a keyword.

    Analyzes top 20 search results on multiple factors:
    - Channel authority (subscribers)
    - Video performance (views, engagement)
    - Content age (newer = easier to compete)
    - Title optimization (how SEO-aware are competitors)
    - Content gaps (what's missing from top results)

    Returns detailed competition report dict.
    """
    # Search for the keyword
    search_results = api.search_videos(keyword, max_results=max_results, order="relevance", relevance_language=language)
    if not search_results:
        return _validated_empty_report(api, keyword, language=language)

    # Get full video details
    video_ids = [v["video_id"] for v in search_results if v["video_id"]]
    if not video_ids:
        return _validated_empty_report(api, keyword, language=language)

    videos = api.get_video_details(video_ids)

    # Get channel details
    channel_ids = list({v["channel_id"] for v in videos if v.get("channel_id")})
    channel_map = {}
    if channel_ids:
        channels = api.get_channel_details(channel_ids)
        channel_map = {c["channel_id"]: c for c in channels}

    # Enrich videos with channel data and cache
    for v in videos:
        ch = channel_map.get(v.get("channel_id"), {})
        v["channel_subs"] = ch.get("subscribers", 0)
        v["channel_video_count"] = ch.get("video_count", 0)
        cache_video(conn, v)

    # ── Compute Scores ────────────────────────────────────
    top_10 = videos[:10]
    all_videos = videos

    authority_score = _authority_score(top_10)
    performance_score = _performance_score(top_10)
    age_score = _age_score(top_10)
    optimization_score = _optimization_score(top_10, keyword)
    saturation_score = _saturation_score(all_videos)

    # Overall difficulty (weighted average)
    difficulty = int(
        authority_score * 0.30 +
        performance_score * 0.25 +
        optimization_score * 0.20 +
        saturation_score * 0.15 +
        age_score * 0.10
    )

    # Difficulty label
    if difficulty >= 75:
        difficulty_label = "Very Hard"
    elif difficulty >= 55:
        difficulty_label = "Hard"
    elif difficulty >= 35:
        difficulty_label = "Medium"
    elif difficulty >= 20:
        difficulty_label = "Easy"
    else:
        difficulty_label = "Very Easy"

    # ── Find Gaps ─────────────────────────────────────────
    gaps = _find_content_gaps(videos, keyword)

    # ── Top Competitors ───────────────────────────────────
    top_competitors = []
    for v in top_10[:5]:
        top_competitors.append({
            "video_id": v["video_id"],
            "title": v.get("title", ""),
            "channel": v.get("channel_title", ""),
            "subscribers": v.get("channel_subs", 0),
            "views": v.get("views", 0),
            "likes": v.get("likes", 0),
            "age_days": _days_since(v.get("published_at", "")),
            "duration_min": v.get("duration_sec", 0) // 60,
            "tags_count": len(v.get("tags", [])),
        })

    return {
        "keyword": keyword,
        "total_results_analyzed": len(all_videos),
        "difficulty": difficulty,
        "difficulty_label": difficulty_label,
        "scores": {
            "authority": authority_score,
            "performance": performance_score,
            "age": age_score,
            "optimization": optimization_score,
            "saturation": saturation_score,
        },
        "stats": {
            "avg_views": _avg(top_10, "views"),
            "avg_likes": _avg(top_10, "likes"),
            "avg_subs": _avg(top_10, "channel_subs"),
            "avg_age_days": int(sum(_days_since(v.get("published_at", "")) for v in top_10) / max(len(top_10), 1)),
            "avg_duration_min": _avg(top_10, "duration_sec") // 60,
            "max_views": max((v.get("views", 0) for v in top_10), default=0),
            "min_views": min((v.get("views", 0) for v in top_10), default=0),
        },
        "content_gaps": gaps,
        "top_competitors": top_competitors,
        "recommendation": _recommendation(difficulty, gaps),
    }


def _validated_empty_report(api: YouTubeAPI, keyword: str, language: str = "en") -> dict:
    """
    Validate whether an empty result is a real opportunity or just no demand.
    Uses YouTube Suggest API to check if people actually search for this.
    """
    # Check 1: Does YouTube Suggest recognize this keyword?
    suggestions = api.get_suggestions(keyword, language=language)
    has_suggestions = len(suggestions) > 0

    # Check 2: Does broader search (first word) return any results?
    first_word = keyword.split()[0] if keyword.split() else keyword
    broader_results = []
    if first_word != keyword and len(first_word) > 2:
        broader_results = api.search_videos(first_word, max_results=5)

    has_broader = len(broader_results) > 0

    if has_suggestions and not has_broader:
        # People search for it but no content exists — first-mover advantage
        return {
            "keyword": keyword,
            "total_results_analyzed": 0,
            "difficulty": 5,
            "difficulty_label": "Low Competition (Emerging Topic)",
            "scores": {"authority": 0, "performance": 0, "age": 0, "optimization": 0, "saturation": 0},
            "stats": {},
            "content_gaps": [
                "Emerging topic with search demand but no dedicated content.",
                f"YouTube autocomplete suggests: {', '.join(suggestions[:5])}",
                "First-mover advantage — create content now to dominate this keyword.",
            ],
            "top_competitors": [],
            "suggestion_count": len(suggestions),
            "recommendation": "Excellent first-mover opportunity! YouTube users search for this but no content exists yet.",
        }

    elif not has_suggestions and not has_broader:
        # Nobody searches for this — don't target it
        return {
            "keyword": keyword,
            "total_results_analyzed": 0,
            "difficulty": 0,
            "difficulty_label": "No Search Demand Detected",
            "scores": {"authority": 0, "performance": 0, "age": 0, "optimization": 0, "saturation": 0},
            "stats": {},
            "content_gaps": [
                "No YouTube autocomplete suggestions found for this keyword.",
                "No existing content found either.",
                "This keyword likely has zero or near-zero search volume.",
            ],
            "top_competitors": [],
            "suggestion_count": 0,
            "recommendation": "Not recommended — no evidence of search demand. Try a more popular variation of this keyword.",
        }

    elif has_suggestions and has_broader:
        # Suggestions exist and related broader content exists — long-tail opportunity
        return {
            "keyword": keyword,
            "total_results_analyzed": 0,
            "difficulty": 15,
            "difficulty_label": "Easy (Specific Niche)",
            "scores": {"authority": 0, "performance": 0, "age": 0, "optimization": 5, "saturation": 0},
            "stats": {},
            "content_gaps": [
                "Specific niche keyword with related broader content available.",
                f"YouTube autocomplete suggests: {', '.join(suggestions[:5])}",
                "Long-tail opportunity — less competitive than broader terms.",
            ],
            "top_competitors": [],
            "suggestion_count": len(suggestions),
            "recommendation": "Good long-tail opportunity. Related content exists but this specific keyword is open.",
        }

    else:
        # Fallback: no suggestions but broader content exists
        return {
            "keyword": keyword,
            "total_results_analyzed": 0,
            "difficulty": 10,
            "difficulty_label": "Very Easy",
            "scores": {"authority": 0, "performance": 0, "age": 0, "optimization": 0, "saturation": 0},
            "stats": {},
            "content_gaps": ["No existing content found — wide open opportunity"],
            "top_competitors": [],
            "suggestion_count": 0,
            "recommendation": "No direct competition found. Consider validating search demand before investing heavily.",
        }


# ── Scoring Functions ─────────────────────────────────────

def _authority_score(videos: list[dict]) -> int:
    """How established are the channels ranking? 0-100."""
    if not videos:
        return 10
    avg_subs = sum(v.get("channel_subs", 0) for v in videos) / len(videos)
    if avg_subs >= 5_000_000:
        return 95
    elif avg_subs >= 1_000_000:
        return 85
    elif avg_subs >= 500_000:
        return 70
    elif avg_subs >= 100_000:
        return 55
    elif avg_subs >= 50_000:
        return 42
    elif avg_subs >= 10_000:
        return 30
    elif avg_subs >= 1_000:
        return 18
    return 8


def _performance_score(videos: list[dict]) -> int:
    """How well are top videos performing? 0-100."""
    if not videos:
        return 10
    avg_views = sum(v.get("views", 0) for v in videos) / len(videos)
    if avg_views >= 5_000_000:
        return 95
    elif avg_views >= 1_000_000:
        return 80
    elif avg_views >= 500_000:
        return 68
    elif avg_views >= 100_000:
        return 55
    elif avg_views >= 50_000:
        return 42
    elif avg_views >= 10_000:
        return 30
    elif avg_views >= 1_000:
        return 18
    return 8


def _age_score(videos: list[dict]) -> int:
    """
    How old are top-ranking videos? 0-100.
    Newer videos ranking = YouTube favors fresh content = easier to compete.
    Older videos ranking = established authority = harder.
    """
    if not videos:
        return 30
    ages = [_days_since(v.get("published_at", "")) for v in videos]
    avg_age = sum(ages) / max(len(ages), 1)

    # Older average = harder (established content dominates)
    if avg_age >= 1800:   # 5+ years
        return 85
    elif avg_age >= 1095: # 3+ years
        return 70
    elif avg_age >= 730:  # 2+ years
        return 55
    elif avg_age >= 365:  # 1+ year
        return 40
    elif avg_age >= 180:  # 6 months
        return 25
    elif avg_age >= 30:   # 1 month
        return 15
    return 5  # Very fresh content ranking = easy to break in


def _optimization_score(videos: list[dict], keyword: str) -> int:
    """
    How SEO-optimized are competitor titles/descriptions? 0-100.
    If competitors aren't optimizing, we can outrank them easily.
    """
    if not videos:
        return 10

    kw_lower = keyword.lower()
    kw_words = set(kw_lower.split())

    optimized_count = 0
    for v in videos:
        title = v.get("title", "").lower()
        desc = v.get("description", "").lower()
        tags = [t.lower() for t in v.get("tags", [])]

        score = 0
        # Exact keyword in title
        if kw_lower in title:
            score += 3
        # Keyword words in title
        elif len(kw_words & set(title.split())) >= len(kw_words) * 0.6:
            score += 2
        # Keyword in description
        if kw_lower in desc:
            score += 1
        # Keyword in tags
        if kw_lower in tags or any(kw_lower in t for t in tags):
            score += 1

        if score >= 3:
            optimized_count += 1

    pct = optimized_count / max(len(videos), 1)
    return int(pct * 100)


def _saturation_score(videos: list[dict]) -> int:
    """
    How saturated is the niche? 0-100.
    Based on how many recent uploads exist for this keyword.
    """
    if not videos:
        return 5

    recent_count = sum(1 for v in videos if _days_since(v.get("published_at", "")) < 90)
    pct_recent = recent_count / max(len(videos), 1)

    if pct_recent >= 0.6:
        return 85  # Very saturated — lots of recent uploads
    elif pct_recent >= 0.4:
        return 60
    elif pct_recent >= 0.2:
        return 35
    return 15


# ── Gap Analysis ──────────────────────────────────────────

def _find_content_gaps(videos: list[dict], keyword: str) -> list[str]:
    """Identify content gaps in existing top videos."""
    gaps = []

    # Check average duration
    durations = [v.get("duration_sec", 0) for v in videos if v.get("duration_sec", 0) > 0]
    if durations:
        avg_dur = sum(durations) / len(durations)
        long_count = sum(1 for d in durations if d > 3600)
        short_count = sum(1 for d in durations if d < 600)

        if short_count > len(durations) * 0.7:
            gaps.append("Most content is short (<10min). A comprehensive long-form video could dominate.")
        if long_count < 2:
            gaps.append("Very few long-form (1hr+) tutorials. Full course format could fill this gap.")

    # Check for recent content
    recent = sum(1 for v in videos if _days_since(v.get("published_at", "")) < 180)
    if recent < 3:
        gaps.append("Little recent content. Updated/current version of this topic could rank well.")

    # Check engagement
    high_engagement = sum(
        1 for v in videos
        if v.get("views", 0) > 0 and v.get("likes", 0) / max(v.get("views", 1), 1) > 0.04
    )
    if high_engagement < len(videos) * 0.3:
        gaps.append("Low engagement rates. Better-quality content with strong hooks could win.")

    # Check for channels with few subscribers ranking
    small_channels = sum(1 for v in videos if v.get("channel_subs", 0) < 10_000)
    if small_channels > len(videos) * 0.3:
        gaps.append("Small channels are ranking — authority is not a barrier for this keyword.")

    if not gaps:
        gaps.append("Competitive niche. Focus on unique angle, better production, or longer content.")

    return gaps


def _recommendation(difficulty: int, gaps: list[str]) -> str:
    if difficulty <= 25:
        return "Go for it! Low competition — a well-optimized video should rank quickly."
    elif difficulty <= 45:
        return "Good opportunity. Focus on title optimization and comprehensive content to outrank."
    elif difficulty <= 65:
        return "Moderate competition. Need strong SEO, longer content, and consistent posting to compete."
    elif difficulty <= 80:
        return "High competition. Consider a unique angle, niche-down, or target long-tail variations."
    return "Very competitive. Target related long-tail keywords instead of this broad term."


# ── Helpers ───────────────────────────────────────────────

def _days_since(iso_date: str) -> int:
    if not iso_date:
        return 365
    try:
        dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).days
    except Exception:
        return 365


def _avg(videos: list[dict], field: str) -> int:
    if not videos:
        return 0
    return int(sum(v.get(field, 0) for v in videos) / len(videos))
