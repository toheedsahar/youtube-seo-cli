"""
OpenAI GPT-4o integration for YouTube metadata generation.
Generates titles, descriptions, tags, and hashtags from video content.
"""

import json
import logging
from typing import Optional
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL_FAST, OPENAI_MODEL_CREATIVE

logger = logging.getLogger(__name__)


def get_client() -> OpenAI:
    if not OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY not set. Set it as environment variable or in config.py"
        )
    return OpenAI(api_key=OPENAI_API_KEY)


def _build_reference_context(api, conn, topic: str, keyword: str) -> str:
    """
    Build reference context from top-performing competitor descriptions.
    Used when no transcript is provided to give GPT-4o structural guidance.
    """
    try:
        search_results = api.search_videos(keyword, max_results=5, order="relevance")
        if not search_results:
            return ""

        video_ids = [v["video_id"] for v in search_results if v["video_id"]]
        if not video_ids:
            return ""

        details = api.get_video_details(video_ids)
        if not details:
            return ""

        # Analyze patterns across top descriptions
        descriptions = [v.get("description", "") for v in details if v.get("description")]
        if not descriptions:
            return ""

        has_chapters = sum(1 for d in descriptions if "0:00" in d or "00:00" in d)
        has_links = sum(1 for d in descriptions if "http" in d)
        has_hashtags = sum(1 for d in descriptions if "#" in d)
        has_cta = sum(1 for d in descriptions if any(w in d.lower() for w in ["subscribe", "like", "comment"]))
        avg_length = sum(len(d) for d in descriptions) // max(len(descriptions), 1)

        # Build context block
        parts = [
            "COMPETITOR DESCRIPTION ANALYSIS (top 5 ranking videos):",
            f"- Average description length: {avg_length} chars",
            f"- {has_chapters}/5 use timestamp chapters",
            f"- {has_links}/5 include external links",
            f"- {has_hashtags}/5 use hashtags",
            f"- {has_cta}/5 include subscribe/like CTAs",
            "",
            "SAMPLE COMPETITOR DESCRIPTIONS (for structural reference):",
        ]

        for i, desc in enumerate(descriptions[:3]):
            # Truncate each to 400 chars
            truncated = desc[:400] + ("..." if len(desc) > 400 else "")
            parts.append(f"\n--- Competitor {i+1} ---")
            parts.append(truncated)

        parts.append("\nUse these patterns to structure a BETTER description than competitors.")
        return "\n".join(parts)

    except Exception as e:
        logger.debug(f"Reference context error: {e}")
        return ""


def generate_metadata(
    topic: str,
    niche: str = "",
    transcript: str = "",
    target_keywords: list[str] = None,
    competition_data: dict = None,
    video_type: str = "long",  # "long" or "short"
    channel_name: str = "",
    api=None,
    conn=None,
    historical_patterns: str = "",
    language: str = "en",
) -> dict:
    """
    Generate SEO-optimized YouTube metadata using GPT-4o.

    Args:
        topic: Video topic or content summary.
        niche: Channel niche (e.g., "Cyber Security").
        transcript: Full or partial video transcript.
        target_keywords: Keywords to embed naturally.
        competition_data: Competition analysis dict (from competition.py).
        video_type: "long" for regular videos, "short" for YouTube Shorts.
        channel_name: Channel name to include in tags.
        api: YouTubeAPI instance (for reference context when no transcript).
        conn: DB connection (for reference context).
        historical_patterns: Pre-built historical patterns text from performance_log.
        language: ISO 639-1 language code (default "en").

    Returns dict with: titles, description, tags, hashtags.
    """
    target_keywords = target_keywords or []
    client = get_client()

    # Build context
    context_parts = []
    if niche:
        context_parts.append(f"Channel niche: {niche}")
    if channel_name:
        context_parts.append(f"Channel name: {channel_name}")
    if video_type == "short":
        context_parts.append("Video type: YouTube Short (under 60 seconds)")
    else:
        context_parts.append("Video type: Long-form educational content")

    # Language instruction
    language_section = ""
    if language and language != "en":
        from config import LANGUAGES
        lang_info = LANGUAGES.get(language, {})
        lang_name = lang_info.get("name", language)
        context_parts.append(f"Target language: {lang_name} ({language})")
        language_section = f"""
LANGUAGE INSTRUCTION:
Generate ALL metadata (titles, description, tags, hashtags) in {lang_name}.
Use culturally appropriate power words and phrasing for {lang_name}-speaking YouTube audiences.
"""

    kw_section = ""
    if target_keywords:
        kw_section = f"""
TARGET KEYWORDS (embed these naturally):
Primary: {target_keywords[0] if target_keywords else ''}
Secondary: {', '.join(target_keywords[1:6]) if len(target_keywords) > 1 else 'none'}
Long-tail: {', '.join(target_keywords[6:12]) if len(target_keywords) > 6 else 'none'}
"""

    comp_section = ""
    if competition_data:
        comp_section = f"""
COMPETITION INSIGHT:
Difficulty: {competition_data.get('difficulty_label', 'Unknown')} ({competition_data.get('difficulty', '?')}/100)
Avg views of top results: {competition_data.get('stats', {}).get('avg_views', '?')}
Content gaps: {'; '.join(competition_data.get('content_gaps', [])[:3])}
"""

    transcript_section = ""
    reference_section = ""
    if transcript:
        # Truncate to ~3000 words for token efficiency
        words = transcript.split()
        if len(words) > 3000:
            truncated = " ".join(words[:1500]) + "\n...[middle truncated]...\n" + " ".join(words[-1500:])
        else:
            truncated = transcript
        transcript_section = f"""
VIDEO TRANSCRIPT (use this to understand the actual content):
{truncated}
"""
    elif api and conn and target_keywords:
        # No transcript — build reference context from competitors
        ref_context = _build_reference_context(api, conn, topic, target_keywords[0])
        if ref_context:
            reference_section = f"\n{ref_context}\n"

    # Historical patterns from performance log (CON 9)
    history_section = ""
    if historical_patterns:
        history_section = f"""
PROVEN PATTERNS (from high-performing videos in this niche):
{historical_patterns}
Use these proven patterns to maximize CTR and views.
"""

    prompt = f"""You are a YouTube SEO expert. Generate optimized metadata for a YouTube video.

{chr(10).join(context_parts)}

TOPIC: {topic}
{kw_section}
{comp_section}
{transcript_section}
{reference_section}
{history_section}
{language_section}

Generate the following in JSON format:

1. "titles" — Array of 5 title options, sorted best-first. Rules:
   - Primary keyword in first 40 characters
   - Total length 50-70 characters
   - Include a power word (Complete, Ultimate, Full Course, Tutorial, etc.)
   - To-the-point, clear, no clickbait
   - Include year (2026) in at least 2 options
   - Each title should take a different angle

2. "description" — Full YouTube description (2000-4000 chars). Structure:
   - First sentence: hook with primary keyword (shown in search preview)
   - 2-3 sentence summary of what viewers will learn
   - Timestamp chapters (format: "0:00 - Topic Name") — make up reasonable ones based on the topic
   - "What You'll Learn:" bullet list (5-8 items)
   - Call to action (subscribe, like, comment)
   - 3 relevant hashtags at the very end

3. "tags" — Array of 20-25 tags. Rules:
   - First tag = exact primary keyword
   - Mix broad ("python") and specific ("python tutorial for beginners 2026")
   - Include the channel name as a tag (if provided)
   - Include 2-3 common misspellings of key terms
   - Total character count under 450

4. "hashtags" — Array of exactly 3 hashtags for above the title

Return ONLY valid JSON, no markdown formatting."""

    response = client.chat.completions.create(
        model=OPENAI_MODEL_CREATIVE,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=4000,
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        lines = raw.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        raw = "\n".join(lines)

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        # Try to extract JSON from response
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            result = json.loads(raw[start:end])
        else:
            result = {
                "titles": [topic],
                "description": raw,
                "tags": target_keywords[:20],
                "hashtags": [],
                "raw_response": raw,
            }

    return {
        "titles": result.get("titles", []),
        "description": result.get("description", ""),
        "tags": result.get("tags", []),
        "hashtags": result.get("hashtags", []),
        "model_used": OPENAI_MODEL_CREATIVE,
    }


def improve_metadata(
    title: str,
    description: str,
    tags: list[str],
    score_report: dict,
    target_keywords: list[str] = None,
) -> dict:
    """
    Improve existing metadata based on SEO score suggestions.
    Uses GPT-4o-mini for cost efficiency (this is a refinement task).
    """
    target_keywords = target_keywords or []
    client = get_client()

    suggestions = score_report.get("suggestions", [])
    if not suggestions:
        return {"title": title, "description": description, "tags": tags, "improved": False}

    prompt = f"""You are a YouTube SEO expert. Improve this video's metadata based on the issues found.

CURRENT TITLE: {title}
CURRENT DESCRIPTION (first 500 chars): {description[:500]}
CURRENT TAGS: {', '.join(tags[:15])}

SEO SCORE: {score_report.get('total_score', '?')}/100 (Grade: {score_report.get('grade', '?')})

ISSUES TO FIX:
{chr(10).join(f'- {s}' for s in suggestions)}

TARGET KEYWORDS: {', '.join(target_keywords[:5])}

Return JSON with improved versions:
{{"title": "improved title", "description": "improved full description", "tags": ["tag1", "tag2", ...]}}

Return ONLY valid JSON."""

    response = client.chat.completions.create(
        model=OPENAI_MODEL_FAST,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.5,
        max_tokens=3000,
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        raw = "\n".join(lines)

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            result = json.loads(raw[start:end])
        else:
            return {"title": title, "description": description, "tags": tags, "improved": False}

    return {
        "title": result.get("title", title),
        "description": result.get("description", description),
        "tags": result.get("tags", tags),
        "improved": True,
        "model_used": OPENAI_MODEL_FAST,
    }
