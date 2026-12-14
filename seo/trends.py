"""
Trend Detection Engine.
Identifies rising keywords, seasonal patterns, and niche-specific trending topics.
Combines YouTube velocity analysis with Google Trends data.
"""

import logging
import time
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional

from seo.api import YouTubeAPI
from db import get_cached_keywords_by_niche, cache_keyword

logger = logging.getLogger(__name__)


def detect_trends(
    api: YouTubeAPI,
    conn,
    niche: str,
    seed_keywords: list[str] = None,
    lookback_days: int = 30,
    language: str = "en",
) -> dict:
    """
    Detect trending topics in a niche.

    Strategy:
    1. Search for recent videos (last 30 days) in the niche
    2. Analyze which videos are getting disproportionate views for their age
    3. Extract their keywords/topics
    4. Compare with cached historical data to find rising keywords

    Returns trend report dict.
    """
    seed_keywords = seed_keywords or []

    # ── Step 1: Find recent high-performing videos ────────
    published_after = (datetime.utcnow() - timedelta(days=lookback_days)).strftime("%Y-%m-%dT00:00:00Z")

    trending_videos = []
    for seed in seed_keywords[:5]:
        results = api.search_videos(
            query=seed,
            max_results=15,
            order="viewCount",
            published_after=published_after,
            relevance_language=language,
        )
        if results:
            video_ids = [v["video_id"] for v in results if v["video_id"]]
            if video_ids:
                details = api.get_video_details(video_ids)
                trending_videos.extend(details)

    # ── Step 2: Calculate view velocity ───────────────────
    # Views per day since upload — high velocity = trending
    scored_videos = []
    for v in trending_videos:
        published = v.get("published_at", "")
        days = _days_since(published)
        if days < 1:
            days = 1
        views = v.get("views", 0)
        velocity = views / days

        scored_videos.append({
            **v,
            "days_old": days,
            "view_velocity": velocity,
        })

    # Sort by view velocity (highest first)
    scored_videos.sort(key=lambda x: x["view_velocity"], reverse=True)

    # ── Step 3: Extract trending keywords from top videos ─
    keyword_velocity = defaultdict(lambda: {"total_velocity": 0, "count": 0, "videos": []})

    for v in scored_videos[:30]:
        # Extract keywords from title
        title_words = _extract_meaningful_phrases(v.get("title", ""))
        tags = v.get("tags", [])
        velocity = v["view_velocity"]

        for phrase in title_words + tags:
            phrase_lower = phrase.lower().strip()
            if len(phrase_lower) < 3:
                continue
            keyword_velocity[phrase_lower]["total_velocity"] += velocity
            keyword_velocity[phrase_lower]["count"] += 1
            keyword_velocity[phrase_lower]["videos"].append(v["video_id"])

    # ── Step 4: Rank trending keywords ────────────────────
    trending_keywords = []
    for kw, data in keyword_velocity.items():
        avg_velocity = data["total_velocity"] / max(data["count"], 1)
        trending_keywords.append({
            "keyword": kw,
            "avg_view_velocity": int(avg_velocity),
            "video_count": data["count"],
            "sample_videos": data["videos"][:3],
        })

    trending_keywords.sort(key=lambda x: x["avg_view_velocity"], reverse=True)

    # ── Step 5: Compare with historical cache ─────────────
    cached = get_cached_keywords_by_niche(conn, niche)
    cached_map = {c["keyword"]: c for c in cached}

    rising = []
    for tk in trending_keywords[:50]:
        kw = tk["keyword"]
        cached_data = cached_map.get(kw)
        if cached_data:
            # Compare current velocity with cached data
            old_views = cached_data.get("avg_views", 0)
            new_velocity = tk["avg_view_velocity"]
            if new_velocity > old_views * 0.01:  # Velocity > 1% of old avg views per day
                rising.append({
                    **tk,
                    "trend": "rising",
                    "old_avg_views": old_views,
                })
        else:
            # New keyword not in cache — could be emerging
            if tk["video_count"] >= 2:
                rising.append({
                    **tk,
                    "trend": "emerging",
                    "old_avg_views": 0,
                })

    # ── Step 6: Top trending videos ───────────────────────
    top_videos = []
    for v in scored_videos[:10]:
        top_videos.append({
            "video_id": v["video_id"],
            "title": v.get("title", ""),
            "channel": v.get("channel_title", ""),
            "views": v.get("views", 0),
            "days_old": v["days_old"],
            "velocity": int(v["view_velocity"]),
        })

    # ── Step 7: Google Trends enrichment ──────────────────
    google_trends = _get_google_trends(niche, seed_keywords)

    # Merge Google rising queries into rising keywords
    if google_trends.get("rising_queries"):
        for gq in google_trends["rising_queries"]:
            # Check if already in our rising list
            existing_kws = {r["keyword"] for r in rising}
            if gq["keyword"] not in existing_kws:
                rising.append({
                    "keyword": gq["keyword"],
                    "avg_view_velocity": 0,
                    "video_count": 0,
                    "sample_videos": [],
                    "trend": "google_rising",
                    "old_avg_views": 0,
                    "google_value": gq.get("value", ""),
                })

    # Tag trend sources
    google_rising_kws = {gq["keyword"] for gq in google_trends.get("rising_queries", [])}
    for r in rising:
        if r.get("trend") == "google_rising":
            r["trend_source"] = "google_rising"
        elif r["keyword"] in google_rising_kws:
            r["trend_source"] = "both"
        else:
            r["trend_source"] = "youtube_velocity"

    return {
        "niche": niche,
        "period": f"Last {lookback_days} days",
        "total_videos_analyzed": len(scored_videos),
        "trending_keywords": trending_keywords[:20],
        "rising_keywords": rising[:15],
        "top_trending_videos": top_videos,
        "google_trends": google_trends,
        "recommendation": _trend_recommendation(rising, trending_keywords),
    }


def _get_google_trends(niche: str, seed_keywords: list[str]) -> dict:
    """
    Get Google Trends data for niche keywords.
    Returns rising queries, seasonal patterns, and interest data.
    """
    try:
        from pytrends.request import TrendReq
    except ImportError:
        logger.debug("pytrends not installed — skipping Google Trends enrichment")
        return {"available": False, "rising_queries": [], "seasonal": {}}

    result = {
        "available": True,
        "rising_queries": [],
        "seasonal": {},
        "interest_by_keyword": {},
    }

    # Use seed keywords (max 5 for pytrends)
    query_keywords = seed_keywords[:5] if seed_keywords else [niche]

    try:
        pytrends = TrendReq(hl="en-US", tz=360, timeout=(10, 25))

        # 1. Interest over time — last 12 months, YouTube-specific
        pytrends.build_payload(query_keywords, cat=0, timeframe="today 12-m", gprop="youtube")

        df = pytrends.interest_over_time()
        if df is not None and not df.empty:
            for kw in query_keywords:
                if kw in df.columns:
                    values = df[kw].tolist()
                    current_month_avg = sum(values[-4:]) / max(len(values[-4:]), 1)
                    same_month_last_year = sum(values[:4]) / max(len(values[:4]), 1) if len(values) >= 48 else 0

                    result["interest_by_keyword"][kw] = {
                        "current_interest": int(current_month_avg),
                        "avg_12m": int(sum(values) / max(len(values), 1)),
                        "peak": int(max(values)) if values else 0,
                    }

                    # Seasonal change
                    if same_month_last_year > 0:
                        change_pct = ((current_month_avg - same_month_last_year) / same_month_last_year) * 100
                        result["seasonal"][kw] = {
                            "change_pct": round(change_pct, 1),
                            "direction": "up" if change_pct > 10 else ("down" if change_pct < -10 else "stable"),
                        }

        time.sleep(2)  # Rate limit

        # 2. Related queries — find rising/breakout terms
        try:
            related = pytrends.related_queries()
            for kw in query_keywords:
                if kw in related and related[kw]:
                    rising_df = related[kw].get("rising")
                    if rising_df is not None and not rising_df.empty:
                        for _, row in rising_df.head(10).iterrows():
                            result["rising_queries"].append({
                                "keyword": str(row.get("query", "")),
                                "value": str(row.get("value", "")),
                                "seed": kw,
                            })
        except Exception as e:
            logger.debug(f"Related queries error: {e}")

    except Exception as e:
        logger.warning(f"Google Trends error: {e}")
        result["available"] = False

    return result


def _extract_meaningful_phrases(title: str) -> list[str]:
    """Extract 2-3 word phrases from a title, removing stop words."""
    import re
    stop_words = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "can", "shall", "to", "of", "in", "for",
        "on", "with", "at", "by", "from", "as", "into", "about", "between",
        "through", "during", "before", "after", "and", "but", "or", "nor",
        "not", "so", "yet", "both", "either", "neither", "each", "every",
        "all", "any", "few", "more", "most", "some", "such", "no", "only",
        "own", "same", "than", "too", "very", "just", "how", "what", "when",
        "where", "which", "who", "whom", "why", "this", "that", "these",
        "those", "i", "me", "my", "you", "your", "he", "him", "his", "she",
        "her", "it", "its", "we", "us", "our", "they", "them", "their",
        "|", "-", "–", "—", "full", "video",
    }

    # Clean title
    clean = re.sub(r"[^\w\s]", " ", title.lower())
    words = [w for w in clean.split() if w not in stop_words and len(w) > 2]

    phrases = []
    # Single meaningful words
    phrases.extend(words[:5])
    # Bigrams
    for i in range(len(words) - 1):
        phrases.append(f"{words[i]} {words[i+1]}")
    # Trigrams
    for i in range(len(words) - 2):
        phrases.append(f"{words[i]} {words[i+1]} {words[i+2]}")

    return phrases


def _days_since(iso_date: str) -> int:
    if not iso_date:
        return 30
    try:
        from datetime import timezone
        dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).days
    except Exception:
        return 30


def _trend_recommendation(rising: list, trending: list) -> str:
    if not rising and not trending:
        return "No strong trends detected. Focus on evergreen content with strong SEO."

    parts = []
    if rising:
        top_rising = [r["keyword"] for r in rising[:3]]
        parts.append(f"Rising topics: {', '.join(top_rising)}. Consider creating content around these soon.")

    if trending:
        top_trending = [t["keyword"] for t in trending[:3]]
        parts.append(f"Hot keywords: {', '.join(top_trending)}. Include these in titles and tags.")

    return " ".join(parts)
