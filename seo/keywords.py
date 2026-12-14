"""
Keyword Research Engine.
Combines YouTube Suggest API (free), YouTube Data API (quota),
Google Trends (free), and competitor tag mining for comprehensive keyword discovery.
"""

import logging
import time
from collections import Counter
from typing import Optional

from seo.api import YouTubeAPI
from db import cache_keyword, get_cached_keyword, cache_video

logger = logging.getLogger(__name__)


def research_keywords(
    api: YouTubeAPI,
    conn,
    topic: str,
    niche: str = None,
    max_suggestions: int = 50,
    max_api_results: int = 20,
    use_cache: bool = True,
    language: str = "en",
) -> list[dict]:
    """
    Full keyword research pipeline for a topic.

    1. YouTube Suggest API (free) — real user search queries
    2. YouTube Data API — top video analysis for volume estimation
    3. Competitor tag mining — extract tags from top-ranking videos

    Returns sorted list of keyword dicts with scores.
    """
    # ── Step 1: Collect suggestions (FREE) ────────────────
    raw_suggestions = api.get_expanded_suggestions(topic, language=language)
    suggestions = raw_suggestions[:max_suggestions]

    # Add the seed topic itself
    all_keywords = list({topic.lower()} | {s.lower() for s in suggestions})

    # ── Step 2: Analyze top videos for seed topic ─────────
    seed_videos = _search_and_analyze(api, conn, topic, max_api_results, language=language)

    # ── Step 3: Mine competitor tags ──────────────────────
    mined_tags = _mine_competitor_tags(seed_videos)

    # Add high-frequency mined tags as keywords
    for tag, count in mined_tags.most_common(30):
        tag_lower = tag.lower()
        if tag_lower not in all_keywords and len(tag_lower) > 3:
            all_keywords.append(tag_lower)

    # ── Step 4: Get Google Trends data for top keywords ───
    # Only query top 10 keywords to respect Google rate limits
    trends_candidates = all_keywords[:10]
    trends_data = _get_trends_volume(trends_candidates)
    if trends_data:
        logger.info(f"Google Trends: got data for {len(trends_data)}/{len(trends_candidates)} keywords")

    # ── Step 5: Score each keyword ────────────────────────
    results = []
    for kw in all_keywords:
        # Check cache first
        if use_cache:
            cached = get_cached_keyword(conn, kw)
            if cached and cached.get("competition") is not None:
                results.append(cached)
                continue

        # Calculate scores based on available data
        kw_data = _score_keyword(api, conn, kw, seed_videos, mined_tags, niche, trends_data, language=language)
        results.append(kw_data)

        # Cache it
        cache_keyword(conn, kw_data)

    # Sort by opportunity score (highest first)
    results.sort(key=lambda x: x.get("opportunity", 0), reverse=True)
    return results


def quick_suggest(api: YouTubeAPI, query: str) -> list[str]:
    """Fast suggestion lookup — just the free Suggest API, no scoring."""
    return api.get_suggestions(query)


def _search_and_analyze(
    api: YouTubeAPI, conn, query: str, max_results: int = 20, language: str = "en"
) -> list[dict]:
    """Search YouTube and get full video details for top results."""
    search_results = api.search_videos(query, max_results=max_results, relevance_language=language)
    if not search_results:
        return []

    video_ids = [v["video_id"] for v in search_results if v["video_id"]]
    if not video_ids:
        return []

    details = api.get_video_details(video_ids)

    # Get channel subscriber counts
    channel_ids = list({v["channel_id"] for v in details if v.get("channel_id")})
    channel_map = {}
    if channel_ids:
        channels = api.get_channel_details(channel_ids)
        channel_map = {c["channel_id"]: c["subscribers"] for c in channels}

    # Enrich with subscriber counts and cache
    for v in details:
        v["channel_subs"] = channel_map.get(v.get("channel_id"), 0)
        cache_video(conn, v)

    return details


def _mine_competitor_tags(videos: list[dict]) -> Counter:
    """Extract and count tags from competitor videos."""
    tag_counter = Counter()
    for v in videos:
        for tag in v.get("tags", []):
            tag_counter[tag.lower()] += 1
    return tag_counter


def _get_trends_volume(keywords: list[str]) -> dict[str, int]:
    """
    Get Google Trends interest scores (0-100) for keywords, YouTube-specific.
    Returns dict mapping keyword -> trends interest score.
    Rate-limited: only queries top batch to avoid Google blocking.
    """
    try:
        from pytrends.request import TrendReq
    except ImportError:
        logger.debug("pytrends not installed — skipping Google Trends volume")
        return {}

    results = {}
    # pytrends accepts max 5 keywords per request
    for i in range(0, len(keywords), 5):
        batch = keywords[i:i + 5]
        try:
            pytrends = TrendReq(hl="en-US", tz=360, timeout=(10, 25))
            pytrends.build_payload(batch, cat=0, timeframe="today 12-m", gprop="youtube")
            df = pytrends.interest_over_time()
            if df is not None and not df.empty:
                for kw in batch:
                    if kw in df.columns:
                        # Average interest over last 12 months
                        results[kw] = int(df[kw].mean())
            time.sleep(2)  # Rate limit protection for Google
        except Exception as e:
            logger.warning(f"Google Trends error for batch {batch}: {e}")
            time.sleep(5)  # Back off on errors

    return results


def _score_keyword(
    api: YouTubeAPI,
    conn,
    keyword: str,
    seed_videos: list[dict],
    mined_tags: Counter,
    niche: str = None,
    trends_data: dict = None,
    language: str = "en",
) -> dict:
    """
    Score a keyword for volume, competition, and opportunity.

    Volume estimation (0-100):
      - 50% from average views of top videos (proxy for search volume)
      - 50% from Google Trends interest (when available)
      - Fallback to views-only when trends unavailable

    Competition score (0-100):
      - Based on avg subscriber count of top channels
      - Based on how optimized competitor titles are
      - Higher = harder to rank

    Opportunity score (0-100):
      - High volume + low competition = high opportunity
    """
    trends_data = trends_data or {}

    # Check if keyword appears in mined tags (quick relevance signal)
    tag_frequency = mined_tags.get(keyword, 0)

    # Check if this keyword matches our seed topic's videos
    keyword_in_seed = any(
        keyword.lower() in (v.get("title", "") + " " + " ".join(v.get("tags", []))).lower()
        for v in seed_videos
    )

    # For the seed topic, we already have video data
    # For other keywords, we estimate from the seed data + tag frequency
    if keyword_in_seed or tag_frequency > 0:
        relevant_videos = [
            v for v in seed_videos
            if keyword.lower() in (v.get("title", "") + " " + " ".join(v.get("tags", []))).lower()
        ]
        if not relevant_videos:
            relevant_videos = seed_videos[:5]  # Use top 5 as proxy
    else:
        relevant_videos = seed_videos[:5]

    # Calculate volume estimate
    if relevant_videos:
        avg_views = sum(v.get("views", 0) for v in relevant_videos) // max(len(relevant_videos), 1)
        avg_subs = sum(v.get("channel_subs", 0) for v in relevant_videos) // max(len(relevant_videos), 1)
    else:
        avg_views = 0
        avg_subs = 0

    views_score = _views_to_volume_score(avg_views)

    # Composite volume: blend views-based score with Google Trends
    trends_score = trends_data.get(keyword)
    if trends_score is not None:
        volume_score = int(views_score * 0.5 + trends_score * 0.5)
        volume_confidence = "trend-backed"
    else:
        volume_score = views_score
        volume_confidence = "estimated"

    competition_score = _compute_competition_score(relevant_videos)
    opportunity_score = _compute_opportunity(volume_score, competition_score, tag_frequency)

    # Volume bucket
    if volume_score >= 70:
        volume_est = "high"
    elif volume_score >= 40:
        volume_est = "medium"
    else:
        volume_est = "low"

    # Find related keywords from suggestions
    related = [
        s for s in api.get_suggestions(keyword, language=language)
        if s.lower() != keyword.lower()
    ][:10]

    return {
        "keyword": keyword,
        "niche": niche,
        "volume_estimate": volume_est,
        "volume_score": volume_score,
        "competition": competition_score,
        "opportunity": opportunity_score,
        "related": related,
        "top_videos": [v["video_id"] for v in relevant_videos[:5]],
        "avg_views": avg_views,
        "avg_subs": avg_subs,
        "tag_frequency": tag_frequency,
        "trends_score": trends_score,
        "volume_confidence": volume_confidence,
        "source": "combined",
    }


def _views_to_volume_score(avg_views: int) -> int:
    """Convert average view count to a 0-100 volume score."""
    if avg_views >= 1_000_000:
        return 95
    elif avg_views >= 500_000:
        return 85
    elif avg_views >= 100_000:
        return 75
    elif avg_views >= 50_000:
        return 65
    elif avg_views >= 10_000:
        return 50
    elif avg_views >= 5_000:
        return 40
    elif avg_views >= 1_000:
        return 25
    elif avg_views >= 100:
        return 10
    return 5


def _compute_competition_score(videos: list[dict]) -> int:
    """
    Competition difficulty 0-100 based on top-ranking videos.
    Higher = harder to rank for this keyword.
    """
    if not videos:
        return 20  # Unknown = assume moderate-low

    # Factor 1: Average subscriber count (0-40 points)
    avg_subs = sum(v.get("channel_subs", 0) for v in videos) / max(len(videos), 1)
    if avg_subs >= 1_000_000:
        sub_score = 40
    elif avg_subs >= 500_000:
        sub_score = 35
    elif avg_subs >= 100_000:
        sub_score = 28
    elif avg_subs >= 10_000:
        sub_score = 20
    elif avg_subs >= 1_000:
        sub_score = 12
    else:
        sub_score = 5

    # Factor 2: Average views of top results (0-30 points)
    avg_views = sum(v.get("views", 0) for v in videos) / max(len(videos), 1)
    if avg_views >= 1_000_000:
        view_score = 30
    elif avg_views >= 100_000:
        view_score = 22
    elif avg_views >= 10_000:
        view_score = 15
    elif avg_views >= 1_000:
        view_score = 8
    else:
        view_score = 3

    # Factor 3: Title optimization (0-30 points)
    # How many top videos have the exact keyword in their title?
    # More optimized titles = more competitive
    # (We check in competition.py more thoroughly, here just a quick estimate)
    optimized_count = 0
    for v in videos[:10]:
        title = v.get("title", "").lower()
        if any(word in title for word in videos[0].get("title", "").lower().split()[:3]):
            optimized_count += 1
    title_opt_score = min(30, optimized_count * 3)

    return min(100, sub_score + view_score + title_opt_score)


def _compute_opportunity(volume: int, competition: int, tag_freq: int) -> int:
    """
    Opportunity score 0-100.
    High volume + low competition = high opportunity.
    Bonus for tag frequency (validates keyword relevance).
    """
    # Base: volume weighted against competition
    if competition == 0:
        competition = 1
    raw = (volume * 1.2) * (100 - competition) / 100

    # Tag frequency bonus (0-10 points)
    tag_bonus = min(10, tag_freq * 2)

    return min(100, int(raw + tag_bonus))
