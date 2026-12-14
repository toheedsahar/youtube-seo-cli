"""
Configuration for the YouTube SEO Pipeline.
API keys, niche definitions, paths, constants.
"""

import os
import json
from pathlib import Path

# Load .env file if present (no dependency needed)
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _key, _, _val = _line.partition("=")
            os.environ.setdefault(_key.strip(), _val.strip())

# ── Paths ─────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
DB_PATH = BASE_DIR / "seo_cache.db"
STATIC_DIR = BASE_DIR / "static"

# ── YouTube Data API v3 ──────────────────────────────────
# Multiple keys for rotation. Add more as needed.
# Each key gets 10,000 quota units/day. search.list costs 100 units.
YOUTUBE_API_KEYS = [
    k.strip() for k in
    os.environ.get("YT_API_KEYS", "").split(",")
    if k.strip()
]

# Switch to next key when current exceeds this usage
QUOTA_SWITCH_THRESHOLD = 9500

# ── OpenAI ────────────────────────────────────────────────
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL_FAST = "gpt-4o-mini"          # Bulk work: keyword grouping, scoring
OPENAI_MODEL_CREATIVE = "gpt-4o"           # Creative: titles, descriptions, tags

# ── YouTube Suggest API (free, no quota) ──────────────────
SUGGEST_URL = "https://suggestqueries.google.com/complete/search"

# ── Niche Definitions ─────────────────────────────────────
# Maps channel niches to seed keywords and related terms for better research
NICHES = {
    "Cyber Security": {
        "seeds": ["cybersecurity", "ethical hacking", "penetration testing", "network security", "bug bounty"],
        "audience": "IT professionals, students, career changers",
    },
    "Programming": {
        "seeds": ["programming", "coding", "software development", "python", "javascript"],
        "audience": "beginner to intermediate developers, CS students",
    },
    "Data Science": {
        "seeds": ["data science", "machine learning", "AI", "deep learning", "data analysis"],
        "audience": "data analysts, ML engineers, researchers",
    },
    "Web Development": {
        "seeds": ["web development", "frontend", "backend", "react", "node.js", "full stack"],
        "audience": "web developers, freelancers, bootcamp students",
    },
    "Digital Marketing": {
        "seeds": ["digital marketing", "SEO", "social media marketing", "dropshipping", "ecommerce"],
        "audience": "marketers, entrepreneurs, small business owners",
    },
    "Finance & Accounting": {
        "seeds": ["finance", "accounting", "investing", "stock market", "financial analysis"],
        "audience": "finance students, accountants, investors",
    },
    "Cloud & DevOps": {
        "seeds": ["AWS", "cloud computing", "DevOps", "Docker", "Kubernetes", "Azure"],
        "audience": "DevOps engineers, cloud architects, sysadmins",
    },
}

# ── SEO Scoring Weights ──────────────────────────────────
SCORE_WEIGHTS = {
    "title": 0.25,
    "description": 0.25,
    "tags": 0.20,
    "thumbnail": 0.10,
    "engagement": 0.10,
    "freshness": 0.10,
}

# ── Title Optimization Rules ──────────────────────────────
TITLE_MIN_LENGTH = 40
TITLE_MAX_LENGTH = 70
TITLE_POWER_WORDS = [
    "Complete", "Ultimate", "Full Course", "Beginner to Advanced",
    "Step by Step", "Masterclass", "Tutorial", "Guide", "2026",
    "Free", "Pro", "Advanced", "Crash Course", "Hands-On",
]

# ── Description Optimization Rules ────────────────────────
DESC_MIN_LENGTH = 1500
DESC_OPTIMAL_LENGTH = 3000
DESC_MAX_LENGTH = 5000
DESC_PRIMARY_KEYWORD_DENSITY = 0.025   # 2.5%
DESC_SECONDARY_KEYWORD_DENSITY = 0.01  # 1%

# ── Tag Rules ─────────────────────────────────────────────
TAG_MIN_COUNT = 15
TAG_MAX_COUNT = 30
TAG_MAX_TOTAL_CHARS = 500

# ── Multi-Language Support ────────────────────────────────
LANGUAGES = {
    "en": {
        "name": "English",
        "suggest_hl": "en",
        "relevance_language": "en",
        "power_words": [
            "Complete", "Ultimate", "Full Course", "Beginner to Advanced",
            "Step by Step", "Masterclass", "Tutorial", "Guide", "2026",
            "Free", "Pro", "Advanced", "Crash Course", "Hands-On",
        ],
        "title_max_length": 70,
    },
    "es": {
        "name": "Spanish",
        "suggest_hl": "es",
        "relevance_language": "es",
        "power_words": [
            "Completo", "Definitivo", "Curso Completo", "Desde Cero",
            "Paso a Paso", "Masterclass", "Tutorial", "Guía", "2026",
            "Gratis", "Pro", "Avanzado", "Curso Rápido", "Práctico",
        ],
        "title_max_length": 75,
    },
    "ar": {
        "name": "Arabic",
        "suggest_hl": "ar",
        "relevance_language": "ar",
        "power_words": [
            "كامل", "شامل", "دورة كاملة", "من الصفر",
            "خطوة بخطوة", "ماستركلاس", "شرح", "دليل", "2026",
            "مجاني", "احترافي", "متقدم", "دورة سريعة", "عملي",
        ],
        "title_max_length": 65,
    },
    "de": {
        "name": "German",
        "suggest_hl": "de",
        "relevance_language": "de",
        "power_words": [
            "Komplett", "Ultimativ", "Vollständiger Kurs", "Anfänger bis Profi",
            "Schritt für Schritt", "Masterclass", "Tutorial", "Leitfaden", "2026",
            "Kostenlos", "Profi", "Fortgeschritten", "Crashkurs", "Praktisch",
        ],
        "title_max_length": 70,
    },
    "fr": {
        "name": "French",
        "suggest_hl": "fr",
        "relevance_language": "fr",
        "power_words": [
            "Complet", "Ultime", "Cours Complet", "Débutant à Expert",
            "Étape par Étape", "Masterclass", "Tutoriel", "Guide", "2026",
            "Gratuit", "Pro", "Avancé", "Cours Accéléré", "Pratique",
        ],
        "title_max_length": 70,
    },
}

# ── Email Alerts ──────────────────────────────────────────
# Set these via environment variables or a .env file. Never hardcode credentials.
ALERT_EMAIL = os.environ.get("ALERT_EMAIL", "")
ALERT_EMAIL_PASSWORD = os.environ.get("ALERT_EMAIL_PASSWORD", "")
ALERT_RECIPIENT = os.environ.get("ALERT_RECIPIENT", "") or ALERT_EMAIL
ALERT_ENABLED = bool(os.environ.get("ALERT_ENABLED", ""))

# ── Server ────────────────────────────────────────────────
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 46404
