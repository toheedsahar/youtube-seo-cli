"""
SEO Score Calculator.
Scores video metadata 0-100 based on YouTube ranking factors.
"""

import re
from typing import Optional
from config import (
    SCORE_WEIGHTS, TITLE_MIN_LENGTH, TITLE_MAX_LENGTH, TITLE_POWER_WORDS,
    DESC_MIN_LENGTH, DESC_OPTIMAL_LENGTH, TAG_MIN_COUNT, TAG_MAX_COUNT,
    TAG_MAX_TOTAL_CHARS,
)


def score_metadata(
    title: str,
    description: str,
    tags: list[str],
    primary_keyword: str = "",
    secondary_keywords: list[str] = None,
    thumbnail_path: str = None,
    has_chapters: bool = False,
    api=None,
) -> dict:
    """
    Score video metadata on a 0-100 scale.

    Args:
        api: Optional YouTubeAPI instance. When provided, tags are validated
             against YouTube Suggest for real search relevance (CON 6).

    Returns dict with:
      - total_score: overall 0-100
      - breakdown: per-factor scores
      - suggestions: list of improvement tips
    """
    secondary_keywords = secondary_keywords or []

    title_result = _score_title(title, primary_keyword, secondary_keywords)
    desc_result = _score_description(description, primary_keyword, secondary_keywords, has_chapters)
    tag_result = _score_tags(tags, primary_keyword, secondary_keywords, api=api)
    thumb_result = _score_thumbnail(thumbnail_path)
    engage_result = _score_engagement(has_chapters, description)
    fresh_result = _score_freshness(title, description, tags)

    # Weighted total
    total = round(
        title_result["score"] * SCORE_WEIGHTS["title"] +
        desc_result["score"] * SCORE_WEIGHTS["description"] +
        tag_result["score"] * SCORE_WEIGHTS["tags"] +
        thumb_result["score"] * SCORE_WEIGHTS["thumbnail"] +
        engage_result["score"] * SCORE_WEIGHTS["engagement"] +
        fresh_result["score"] * SCORE_WEIGHTS["freshness"]
    )

    # Collect all suggestions
    suggestions = (
        title_result["suggestions"] +
        desc_result["suggestions"] +
        tag_result["suggestions"] +
        thumb_result["suggestions"] +
        engage_result["suggestions"] +
        fresh_result["suggestions"]
    )

    # Grade
    if total >= 90:
        grade = "A+"
    elif total >= 80:
        grade = "A"
    elif total >= 70:
        grade = "B"
    elif total >= 60:
        grade = "C"
    elif total >= 50:
        grade = "D"
    else:
        grade = "F"

    return {
        "total_score": total,
        "grade": grade,
        "breakdown": {
            "title": {"score": title_result["score"], "weight": SCORE_WEIGHTS["title"]},
            "description": {"score": desc_result["score"], "weight": SCORE_WEIGHTS["description"]},
            "tags": {"score": tag_result["score"], "weight": SCORE_WEIGHTS["tags"]},
            "thumbnail": {"score": thumb_result["score"], "weight": SCORE_WEIGHTS["thumbnail"]},
            "engagement": {"score": engage_result["score"], "weight": SCORE_WEIGHTS["engagement"]},
            "freshness": {"score": fresh_result["score"], "weight": SCORE_WEIGHTS["freshness"]},
        },
        "suggestions": suggestions,
    }


# ── Title Scoring ─────────────────────────────────────────

def _score_title(title: str, primary_kw: str, secondary_kws: list[str]) -> dict:
    score = 0
    suggestions = []
    title_lower = title.lower()
    kw_lower = primary_kw.lower() if primary_kw else ""

    # Length check (0-20 points)
    length = len(title)
    if TITLE_MIN_LENGTH <= length <= TITLE_MAX_LENGTH:
        score += 20
    elif length < TITLE_MIN_LENGTH:
        score += 8
        suggestions.append(f"Title too short ({length} chars). Aim for {TITLE_MIN_LENGTH}-{TITLE_MAX_LENGTH} chars.")
    else:
        score += 12
        suggestions.append(f"Title slightly long ({length} chars). YouTube may truncate after ~60 chars in search.")

    # Primary keyword in title (0-30 points)
    if kw_lower and kw_lower in title_lower:
        # In first half = better
        first_half = title_lower[:len(title_lower)//2]
        if kw_lower in first_half:
            score += 30
        else:
            score += 22
            suggestions.append("Move primary keyword closer to the beginning of the title.")
    elif kw_lower:
        # Check partial keyword match
        kw_words = kw_lower.split()
        matched = sum(1 for w in kw_words if w in title_lower)
        if matched >= len(kw_words) * 0.5:
            score += 12
            suggestions.append(f"Title contains partial keyword. Try including exact phrase: \"{primary_kw}\"")
        else:
            suggestions.append(f"Primary keyword \"{primary_kw}\" not found in title.")

    # Secondary keywords (0-15 points)
    if secondary_kws:
        matched_secondary = sum(1 for kw in secondary_kws if kw.lower() in title_lower)
        score += min(15, matched_secondary * 5)

    # Power words (0-15 points)
    power_found = [pw for pw in TITLE_POWER_WORDS if pw.lower() in title_lower]
    if power_found:
        score += min(15, len(power_found) * 5)
    else:
        suggestions.append("Add a power word (Complete, Ultimate, Tutorial, 2026, etc.) for better CTR.")

    # No excessive caps (0-10 points)
    caps_ratio = sum(1 for c in title if c.isupper()) / max(len(title), 1)
    if caps_ratio < 0.4:
        score += 10
    else:
        score += 3
        suggestions.append("Reduce excessive capitalization — it looks spammy.")

    # Clarity — no special characters overuse (0-10 points)
    special_count = len(re.findall(r"[!@#$%^&*(){}|<>]", title))
    if special_count <= 2:
        score += 10
    else:
        score += 4
        suggestions.append("Too many special characters in title. Keep it clean and readable.")

    return {"score": min(100, score), "suggestions": suggestions}


# ── Description Scoring ───────────────────────────────────

def _score_description(desc: str, primary_kw: str, secondary_kws: list[str], has_chapters: bool) -> dict:
    score = 0
    suggestions = []
    desc_lower = desc.lower()
    kw_lower = primary_kw.lower() if primary_kw else ""

    # Length (0-25 points)
    length = len(desc)
    if length >= DESC_OPTIMAL_LENGTH:
        score += 25
    elif length >= DESC_MIN_LENGTH:
        score += 18
    elif length >= 500:
        score += 10
        suggestions.append(f"Description is short ({length} chars). Aim for {DESC_OPTIMAL_LENGTH}+ chars.")
    else:
        score += 3
        suggestions.append(f"Description very short ({length} chars). Write at least {DESC_MIN_LENGTH} chars.")

    # Primary keyword in first 150 chars (0-20 points)
    first_150 = desc_lower[:150]
    if kw_lower and kw_lower in first_150:
        score += 20
    elif kw_lower and kw_lower in desc_lower:
        score += 10
        suggestions.append("Move primary keyword to the first 1-2 sentences (shown in search preview).")
    elif kw_lower:
        suggestions.append("Primary keyword not found in description at all.")

    # Keyword density (0-15 points)
    if kw_lower and len(desc_lower) > 0:
        kw_count = desc_lower.count(kw_lower)
        word_count = len(desc_lower.split())
        density = (kw_count * len(kw_lower.split())) / max(word_count, 1)
        if 0.015 <= density <= 0.035:
            score += 15
        elif density > 0:
            score += 8
            if density < 0.015:
                suggestions.append("Keyword density too low. Mention the keyword 2-3 more times naturally.")
            elif density > 0.035:
                suggestions.append("Keyword stuffing detected. Reduce keyword repetition for natural flow.")

    # Chapters/timestamps (0-15 points)
    timestamp_pattern = r"\d{1,2}:\d{2}"
    timestamp_count = len(re.findall(timestamp_pattern, desc))
    if timestamp_count >= 3 or has_chapters:
        score += 15
    elif timestamp_count >= 1:
        score += 8
    else:
        suggestions.append("Add timestamps/chapters (e.g., '0:00 - Introduction'). YouTube uses these as chapters.")

    # Links/CTA (0-10 points)
    has_link = "http" in desc_lower or "www." in desc_lower
    has_cta = any(w in desc_lower for w in ["subscribe", "like", "comment", "share", "download"])
    if has_link and has_cta:
        score += 10
    elif has_link or has_cta:
        score += 5
    else:
        suggestions.append("Add a call-to-action (subscribe, like) and relevant links.")

    # Hashtags (0-10 points)
    hashtags = re.findall(r"#\w+", desc)
    if 1 <= len(hashtags) <= 5:
        score += 10
    elif len(hashtags) > 5:
        score += 5
        suggestions.append("Too many hashtags. YouTube shows up to 3 above the title. Use 3-5 max.")
    else:
        suggestions.append("Add 3 relevant hashtags (e.g., #Python #Tutorial #2026).")

    # Secondary keywords (0-5 points)
    if secondary_kws:
        matched = sum(1 for kw in secondary_kws if kw.lower() in desc_lower)
        score += min(5, matched * 2)

    return {"score": min(100, score), "suggestions": suggestions}


# ── Tag Scoring ───────────────────────────────────────────

def _score_tags(tags: list[str], primary_kw: str, secondary_kws: list[str], api=None) -> dict:
    score = 0
    suggestions = []
    kw_lower = primary_kw.lower() if primary_kw else ""

    if not tags:
        suggestions.append("No tags provided. Add 15-30 relevant tags.")
        return {"score": 0, "suggestions": suggestions}

    # Count (0-15 points) — reduced from 25 to make room for relevance
    count = len(tags)
    if TAG_MIN_COUNT <= count <= TAG_MAX_COUNT:
        score += 15
    elif count > TAG_MAX_COUNT:
        score += 10
        suggestions.append(f"Too many tags ({count}). YouTube may ignore excess tags. Keep 15-30.")
    elif count >= 8:
        score += 10
        suggestions.append(f"Only {count} tags. Add more to reach 15-30 for better discoverability.")
    else:
        score += 3
        suggestions.append(f"Very few tags ({count}). Aim for at least {TAG_MIN_COUNT}.")

    # Total character count (0-15 points)
    total_chars = sum(len(t) for t in tags)
    if total_chars <= TAG_MAX_TOTAL_CHARS:
        score += 15
    else:
        score += 8
        suggestions.append(f"Total tag length ({total_chars} chars) exceeds YouTube's {TAG_MAX_TOTAL_CHARS} char limit.")

    # Primary keyword as first tag (0-20 points)
    tags_lower = [t.lower() for t in tags]
    if kw_lower:
        if tags_lower and kw_lower == tags_lower[0]:
            score += 20
        elif kw_lower in tags_lower:
            score += 12
            suggestions.append("Move primary keyword to the first tag position.")
        else:
            score += 0
            suggestions.append(f"Primary keyword \"{primary_kw}\" not found in tags.")

    # Tag variety — mix of broad and specific (0-15 points) — reduced from 20
    short_tags = sum(1 for t in tags if len(t.split()) <= 2)
    long_tags = sum(1 for t in tags if len(t.split()) >= 3)
    if short_tags > 0 and long_tags > 0:
        score += 15
    elif short_tags > 0 or long_tags > 0:
        score += 8
        suggestions.append("Mix broad tags ('python') with specific long-tail tags ('python tutorial for beginners').")

    # Tag relevance via YouTube Suggest (0-15 points) — NEW for CON 6
    if api and kw_lower:
        try:
            suggest_results = api.get_suggestions(kw_lower)
            suggest_set = {s.lower() for s in suggest_results}
            validated = 0
            for tag in tags_lower:
                if tag in suggest_set or any(tag in s for s in suggest_set):
                    validated += 1
            if count > 0:
                relevance_pct = validated / count
                if relevance_pct >= 0.3:
                    score += 15
                elif relevance_pct >= 0.15:
                    score += 10
                elif relevance_pct > 0:
                    score += 5
                else:
                    suggestions.append("None of your tags match real YouTube searches. Use YouTube autocomplete for tag ideas.")
        except Exception:
            score += 8  # Fallback if API call fails
    else:
        score += 8  # Skip relevance check when no API — give partial credit

    # Secondary keywords in tags (0-20 points)
    if secondary_kws:
        matched = sum(1 for kw in secondary_kws if kw.lower() in tags_lower or
                       any(kw.lower() in t for t in tags_lower))
        pct = matched / max(len(secondary_kws), 1)
        score += int(pct * 20)

    return {"score": min(100, score), "suggestions": suggestions}


# ── Thumbnail Scoring ─────────────────────────────────────

def _score_thumbnail(thumbnail_path: Optional[str]) -> dict:
    if not thumbnail_path:
        return {
            "score": 20,
            "suggestions": ["No custom thumbnail. YouTube auto-generated thumbnails get ~30% fewer clicks."],
        }

    import os
    if not os.path.exists(thumbnail_path):
        return {
            "score": 10,
            "suggestions": [f"Thumbnail file not found: {thumbnail_path}"],
        }

    score = 0
    suggestions = []

    # File size check (0-10 points)
    file_size = os.path.getsize(thumbnail_path)
    if file_size > 2_000_000:
        suggestions.append("Thumbnail exceeds 2MB limit. Compress the image.")
        score += 3
    elif file_size > 50_000:
        score += 10
    else:
        score += 5
        suggestions.append("Thumbnail file is very small. May be low quality.")

    # Try Pillow analysis
    try:
        from PIL import Image, ImageFilter

        img = Image.open(thumbnail_path)

        # Dimensions & aspect ratio (0-25 points)
        w, h = img.size
        if w == 1280 and h == 720:
            score += 25
        elif w >= 1280 and abs(w / max(h, 1) - 16 / 9) < 0.1:
            score += 20
        elif w >= 640:
            score += 12
            suggestions.append(f"Thumbnail is {w}x{h}. Optimal is 1280x720 (16:9 aspect ratio).")
        else:
            score += 5
            suggestions.append(f"Thumbnail resolution too low ({w}x{h}). Use 1280x720 for best quality.")

        # Format check (0-10 points)
        fmt = (img.format or "").upper()
        if fmt in ("JPEG", "JPG", "PNG"):
            score += 10
        elif fmt in ("WEBP", "BMP"):
            score += 6
            suggestions.append(f"Thumbnail is {fmt}. YouTube prefers JPG or PNG format.")
        else:
            score += 2
            suggestions.append(f"Unusual thumbnail format: {fmt}. Use JPG or PNG.")

        # Color diversity (0-20 points)
        small = img.resize((50, 50)).convert("RGB")
        colors = small.getcolors(maxcolors=2500) or []
        unique_colors = len(colors)
        if unique_colors >= 100:
            score += 20
        elif unique_colors >= 40:
            score += 14
        elif unique_colors >= 15:
            score += 8
        else:
            score += 3
            suggestions.append("Thumbnail has low color diversity. Use contrasting colors to stand out.")

        # Brightness & contrast (0-15 points)
        grayscale = img.convert("L")
        pixels = list(grayscale.getdata())
        if pixels:
            avg_brightness = sum(pixels) / len(pixels)
            if 60 <= avg_brightness <= 200:
                score += 15
            elif 40 <= avg_brightness <= 220:
                score += 10
            else:
                score += 4
                if avg_brightness < 60:
                    suggestions.append("Thumbnail is too dark. Brighten it for better visibility in search.")
                else:
                    suggestions.append("Thumbnail is too bright/washed out. Add contrast.")

        # Text detection heuristic (0-20 points)
        edges = grayscale.filter(ImageFilter.FIND_EDGES)
        edge_pixels = list(edges.getdata())
        avg_edge = sum(edge_pixels) / max(len(edge_pixels), 1)
        if 15 <= avg_edge <= 80:
            score += 20
        elif avg_edge > 80:
            score += 12
            suggestions.append("Thumbnail may have too much text/detail. Keep text large and minimal (3-5 words max).")
        else:
            score += 8
            suggestions.append("Consider adding 2-4 words of large text to the thumbnail for better CTR.")

        img.close()

    except ImportError:
        score += 30
        suggestions.append("Install Pillow (pip install Pillow) for detailed thumbnail analysis.")
    except Exception as e:
        score += 15
        suggestions.append(f"Could not analyze thumbnail image: {str(e)}")

    return {"score": min(100, score), "suggestions": suggestions}


# ── Engagement Prediction ─────────────────────────────────

def _score_engagement(has_chapters: bool, description: str) -> dict:
    score = 0
    suggestions = []

    # Chapters / timestamps
    if has_chapters or re.findall(r"\d{1,2}:\d{2}", description):
        score += 40

    # Question in description (encourages comments)
    if "?" in description:
        score += 20
    else:
        suggestions.append("Ask a question in your description to encourage comments.")

    # Subscribe/like CTA
    desc_lower = description.lower()
    if "subscribe" in desc_lower:
        score += 15
    if "like" in desc_lower or "thumbs up" in desc_lower:
        score += 10
    if "comment" in desc_lower:
        score += 15

    if score < 40:
        suggestions.append("Add engagement CTAs: ask viewers to subscribe, like, and comment.")

    return {"score": min(100, score), "suggestions": suggestions}


# ── Freshness ─────────────────────────────────────────────

def _score_freshness(title: str, description: str, tags: list[str]) -> dict:
    import datetime
    score = 0
    suggestions = []
    current_year = str(datetime.date.today().year)
    combined = (title + " " + description + " " + " ".join(tags)).lower()

    # Current year mentioned
    if current_year in combined:
        score += 50
    else:
        suggestions.append(f"Add '{current_year}' to title or description to signal fresh content.")

    # Trending words
    trending_words = ["latest", "new", "updated", "modern", current_year]
    found = sum(1 for w in trending_words if w in combined)
    score += min(50, found * 15)

    return {"score": min(100, score), "suggestions": suggestions}
