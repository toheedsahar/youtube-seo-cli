"""
Metadata Optimizer — ties everything together.
Full pipeline: research → compete → generate → score → improve.
"""

import logging
from typing import Optional

from seo.api import YouTubeAPI
from seo.keywords import research_keywords
from seo.competition import analyze_competition
from seo.scorer import score_metadata
from seo.llm import generate_metadata, improve_metadata
from seo.health import run_health_checks, PipelineHaltError
from seo.alerts import send_health_alert
from db import save_report, get_performance_history

logger = logging.getLogger(__name__)


def _get_historical_patterns(conn, niche: str) -> str:
    """
    Extract proven patterns from performance_log for a niche.
    Returns a formatted text block for the LLM prompt.
    """
    history = get_performance_history(conn, niche=niche, limit=50)
    if not history:
        return ""

    # Filter for high-performing videos
    good = [h for h in history if (h.get("actual_ctr") or 0) >= 5.0 or (h.get("actual_views_30d") or 0) >= 5000]
    if not good:
        return ""

    # Analyze patterns
    titles = [h["title_used"] for h in good if h.get("title_used")]
    avg_desc_len = sum(h.get("desc_length", 0) for h in good) // max(len(good), 1)
    avg_tags = sum(h.get("tags_count", 0) for h in good) // max(len(good), 1)

    # Count power words
    from collections import Counter
    all_power = []
    for h in good:
        all_power.extend(h.get("power_words_used", []))
    top_words = Counter(all_power).most_common(5)

    parts = [
        f"Based on {len(good)} high-performing videos in '{niche}':",
        f"- Average description length: {avg_desc_len} chars",
        f"- Average tag count: {avg_tags}",
    ]
    if top_words:
        parts.append(f"- Most effective power words: {', '.join(w[0] for w in top_words)}")
    if titles:
        parts.append("- Top-performing titles for reference:")
        for t in titles[:3]:
            parts.append(f"  * {t}")

    return "\n".join(parts)


def full_optimize(
    api: YouTubeAPI,
    conn,
    topic: str,
    niche: str = "",
    transcript: str = "",
    channel_name: str = "",
    video_type: str = "long",
    max_keywords: int = 30,
    auto_improve: bool = True,
    language: str = "en",
) -> dict:
    """
    Complete SEO optimization pipeline.

    1. Research keywords for the topic
    2. Analyze competition for top keyword
    3. Generate metadata via LLM
    4. Score the generated metadata
    5. If score < 80, improve and re-score

    Returns comprehensive report dict.
    """
    # ── Pre-flight: Validate all dependencies ────────────
    health = run_health_checks(api, conn, require_llm=True)
    if not health["healthy"]:
        send_health_alert(health["failures"])
        raise PipelineHaltError(health["failures"])

    # ── Step 1: Keyword Research ──────────────────────────
    keywords = research_keywords(api, conn, topic, niche=niche, max_suggestions=max_keywords, language=language)

    # Extract top keywords for the LLM
    top_keywords = [kw["keyword"] for kw in keywords[:12]]
    if not top_keywords:
        top_keywords = [topic]

    # ── Step 2: Competition Analysis ──────────────────────
    primary_keyword = top_keywords[0]
    competition = analyze_competition(api, conn, primary_keyword, language=language)

    # ── Step 3: Generate Metadata via LLM ─────────────────
    historical_patterns = _get_historical_patterns(conn, niche) if niche else ""
    metadata = generate_metadata(
        topic=topic,
        niche=niche,
        transcript=transcript,
        target_keywords=top_keywords,
        competition_data=competition,
        video_type=video_type,
        channel_name=channel_name,
        api=api,
        conn=conn,
        historical_patterns=historical_patterns,
        language=language,
    )

    # Pick best title
    titles = metadata.get("titles", [topic])
    best_title = titles[0] if titles else topic
    description = metadata.get("description", "")
    tags = metadata.get("tags", top_keywords[:20])
    hashtags = metadata.get("hashtags", [])

    # ── Step 4: Score ─────────────────────────────────────
    has_chapters = any(":" in line and line.strip()[0].isdigit() for line in description.split("\n"))
    score_report = score_metadata(
        title=best_title,
        description=description,
        tags=tags,
        primary_keyword=primary_keyword,
        secondary_keywords=top_keywords[1:6],
        has_chapters=has_chapters,
        api=api,
    )

    # ── Step 5: Auto-improve if score < 80 ────────────────
    improved = False
    if auto_improve and score_report["total_score"] < 80:
        improved_data = improve_metadata(
            title=best_title,
            description=description,
            tags=tags,
            score_report=score_report,
            target_keywords=top_keywords[:5],
        )
        if improved_data.get("improved"):
            best_title = improved_data["title"]
            description = improved_data["description"]
            tags = improved_data["tags"]
            improved = True

            # Re-score after improvement
            has_chapters = any(":" in line and line.strip()[0].isdigit() for line in description.split("\n"))
            score_report = score_metadata(
                title=best_title,
                description=description,
                tags=tags,
                primary_keyword=primary_keyword,
                secondary_keywords=top_keywords[1:6],
                has_chapters=has_chapters,
                api=api,
            )

    # ── Build Final Report ────────────────────────────────
    report = {
        "topic": topic,
        "niche": niche,
        "primary_keyword": primary_keyword,
        "keywords": keywords[:20],
        "competition": competition,
        "titles": titles,
        "best_title": best_title,
        "description": description,
        "tags": tags,
        "hashtags": hashtags,
        "seo_score": score_report["total_score"],
        "grade": score_report["grade"],
        "score_breakdown": score_report["breakdown"],
        "suggestions": score_report["suggestions"],
        "auto_improved": improved,
        "model_used": metadata.get("model_used", ""),
    }

    # Save to database
    save_report(conn, {
        "topic": topic,
        "niche": niche,
        "keywords": keywords[:20],
        "competition": competition,
        "titles": titles,
        "optimized_desc": description,
        "optimized_tags": tags,
        "seo_score": score_report["total_score"],
        "model_used": metadata.get("model_used", ""),
    })

    return report


def optimize_existing(
    conn,
    title: str,
    description: str,
    tags: list[str],
    primary_keyword: str = "",
    secondary_keywords: list[str] = None,
) -> dict:
    """
    Score and optionally improve existing metadata (no keyword research needed).
    Useful for quick optimization of already-written metadata.
    """
    secondary_keywords = secondary_keywords or []

    has_chapters = any(":" in line and line.strip()[0].isdigit() for line in description.split("\n"))
    score_report = score_metadata(
        title=title,
        description=description,
        tags=tags,
        primary_keyword=primary_keyword,
        secondary_keywords=secondary_keywords,
        has_chapters=has_chapters,
    )

    result = {
        "original_title": title,
        "seo_score": score_report["total_score"],
        "grade": score_report["grade"],
        "breakdown": score_report["breakdown"],
        "suggestions": score_report["suggestions"],
    }

    # Auto-improve if score < 75
    if score_report["total_score"] < 75:
        improved = improve_metadata(
            title=title,
            description=description,
            tags=tags,
            score_report=score_report,
            target_keywords=[primary_keyword] + secondary_keywords[:4] if primary_keyword else secondary_keywords[:5],
        )
        if improved.get("improved"):
            result["improved_title"] = improved["title"]
            result["improved_description"] = improved["description"]
            result["improved_tags"] = improved["tags"]

            # Re-score
            new_score = score_metadata(
                title=improved["title"],
                description=improved["description"],
                tags=improved["tags"],
                primary_keyword=primary_keyword,
                secondary_keywords=secondary_keywords,
                has_chapters=has_chapters,
            )
            result["improved_score"] = new_score["total_score"]
            result["improved_grade"] = new_score["grade"]

    return result
