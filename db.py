"""
SQLite database for caching keyword data, video analysis, API key usage, and SEO reports.
Uses WAL mode for concurrent read/write from dashboard + pipeline.
"""

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from config import DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL UNIQUE,
    daily_usage INTEGER DEFAULT 0,
    last_reset  TEXT,              -- ISO date string YYYY-MM-DD
    enabled     INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS keyword_cache (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword         TEXT UNIQUE NOT NULL,
    niche           TEXT,
    volume_estimate TEXT,          -- high / medium / low
    competition     INTEGER,       -- 0-100
    opportunity     INTEGER,       -- 0-100
    related         TEXT,          -- JSON array of strings
    top_videos      TEXT,          -- JSON array of video IDs
    avg_views       INTEGER,
    avg_subs        INTEGER,
    source          TEXT,          -- suggest_api / data_api / competitor_tags / combined
    updated_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_analysis (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id        TEXT UNIQUE NOT NULL,
    title           TEXT,
    channel_title   TEXT,
    channel_id      TEXT,
    views           INTEGER DEFAULT 0,
    likes           INTEGER DEFAULT 0,
    comments        INTEGER DEFAULT 0,
    channel_subs    INTEGER DEFAULT 0,
    duration_sec    INTEGER DEFAULT 0,
    tags            TEXT,          -- JSON array
    description     TEXT,
    published_at    TEXT,
    category_id     TEXT,
    fetched_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS seo_reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    topic           TEXT NOT NULL,
    niche           TEXT,
    transcript_hash TEXT,          -- SHA256 of transcript if used
    keywords        TEXT,          -- JSON: researched keywords
    competition     TEXT,          -- JSON: competition analysis
    titles          TEXT,          -- JSON: list of title options with scores
    optimized_desc  TEXT,
    optimized_tags  TEXT,          -- JSON array
    seo_score       INTEGER,
    model_used      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_keyword_cache_keyword ON keyword_cache(keyword);
CREATE INDEX IF NOT EXISTS idx_keyword_cache_niche ON keyword_cache(niche);
CREATE INDEX IF NOT EXISTS idx_video_analysis_video_id ON video_analysis(video_id);
CREATE INDEX IF NOT EXISTS idx_seo_reports_topic ON seo_reports(topic);
"""


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = get_connection(db_path)
    conn.executescript(_SCHEMA)
    conn.commit()
    _run_migrations(conn)
    return conn


def _run_migrations(conn: sqlite3.Connection) -> None:
    """Safe ALTER TABLE migrations — each wrapped in try/except for idempotency."""
    migrations = [
        # CON 1: Google Trends volume data
        "ALTER TABLE keyword_cache ADD COLUMN trends_score INTEGER",
        "ALTER TABLE keyword_cache ADD COLUMN volume_confidence TEXT DEFAULT 'estimated'",
    ]
    for sql in migrations:
        try:
            conn.execute(sql)
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

    # CON 3: Rank tracking history
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS rank_history (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id     TEXT NOT NULL,
            keyword      TEXT NOT NULL,
            position     INTEGER,        -- 1-based rank, NULL if not found
            search_depth INTEGER DEFAULT 50,
            checked_at   TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_rank_video ON rank_history(video_id);
        CREATE INDEX IF NOT EXISTS idx_rank_keyword ON rank_history(keyword);
    """)

    # CON 9: Performance logging for historical learning
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS performance_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id        TEXT,
            niche           TEXT,
            title_used      TEXT,
            desc_length     INTEGER,
            tags_count      INTEGER,
            actual_ctr      REAL,
            actual_views_30d INTEGER,
            seo_score       INTEGER,
            power_words_used TEXT,          -- JSON array
            logged_at       TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_perf_niche ON performance_log(niche);
        CREATE INDEX IF NOT EXISTS idx_perf_video ON performance_log(video_id);
    """)
    conn.commit()


# ── API Key Management ────────────────────────────────────

def add_api_key(conn: sqlite3.Connection, key: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO api_keys (key, last_reset) VALUES (?, ?)",
        (key, date.today().isoformat()),
    )
    conn.commit()


def get_active_key(conn: sqlite3.Connection, threshold: int = 9500) -> Optional[str]:
    today = date.today().isoformat()

    # Reset usage for keys whose last_reset is not today
    conn.execute(
        "UPDATE api_keys SET daily_usage = 0, last_reset = ? WHERE last_reset != ? OR last_reset IS NULL",
        (today, today),
    )
    conn.commit()

    row = conn.execute(
        "SELECT key FROM api_keys WHERE enabled = 1 AND daily_usage < ? ORDER BY daily_usage ASC LIMIT 1",
        (threshold,),
    ).fetchone()
    return row["key"] if row else None


def increment_usage(conn: sqlite3.Connection, key: str, cost: int = 1) -> None:
    conn.execute(
        "UPDATE api_keys SET daily_usage = daily_usage + ? WHERE key = ?",
        (cost, key),
    )
    conn.commit()


def get_all_keys(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT id, key, daily_usage, last_reset, enabled FROM api_keys").fetchall()
    return [dict(r) for r in rows]


# ── Keyword Cache ─────────────────────────────────────────

def cache_keyword(conn: sqlite3.Connection, data: dict) -> None:
    conn.execute(
        """INSERT INTO keyword_cache
           (keyword, niche, volume_estimate, competition, opportunity,
            related, top_videos, avg_views, avg_subs, source,
            trends_score, volume_confidence)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(keyword) DO UPDATE SET
             niche=excluded.niche, volume_estimate=excluded.volume_estimate,
             competition=excluded.competition, opportunity=excluded.opportunity,
             related=excluded.related, top_videos=excluded.top_videos,
             avg_views=excluded.avg_views, avg_subs=excluded.avg_subs,
             source=excluded.source, trends_score=excluded.trends_score,
             volume_confidence=excluded.volume_confidence, updated_at=datetime('now')
        """,
        (
            data["keyword"], data.get("niche"), data.get("volume_estimate"),
            data.get("competition"), data.get("opportunity"),
            json.dumps(data.get("related", [])),
            json.dumps(data.get("top_videos", [])),
            data.get("avg_views"), data.get("avg_subs"),
            data.get("source", "combined"),
            data.get("trends_score"), data.get("volume_confidence", "estimated"),
        ),
    )
    conn.commit()


def get_cached_keyword(conn: sqlite3.Connection, keyword: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM keyword_cache WHERE keyword = ?", (keyword,)
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["related"] = json.loads(d["related"]) if d["related"] else []
    d["top_videos"] = json.loads(d["top_videos"]) if d["top_videos"] else []
    return d


def get_cached_keywords_by_niche(conn: sqlite3.Connection, niche: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM keyword_cache WHERE niche = ? ORDER BY opportunity DESC", (niche,)
    ).fetchall()
    results = []
    for row in rows:
        d = dict(row)
        d["related"] = json.loads(d["related"]) if d["related"] else []
        d["top_videos"] = json.loads(d["top_videos"]) if d["top_videos"] else []
        results.append(d)
    return results


# ── Video Analysis ────────────────────────────────────────

def cache_video(conn: sqlite3.Connection, data: dict) -> None:
    conn.execute(
        """INSERT INTO video_analysis
           (video_id, title, channel_title, channel_id, views, likes, comments,
            channel_subs, duration_sec, tags, description, published_at, category_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(video_id) DO UPDATE SET
             title=excluded.title, views=excluded.views, likes=excluded.likes,
             comments=excluded.comments, channel_subs=excluded.channel_subs,
             tags=excluded.tags, description=excluded.description,
             fetched_at=datetime('now')
        """,
        (
            data["video_id"], data.get("title"), data.get("channel_title"),
            data.get("channel_id"), data.get("views", 0), data.get("likes", 0),
            data.get("comments", 0), data.get("channel_subs", 0),
            data.get("duration_sec", 0), json.dumps(data.get("tags", [])),
            data.get("description"), data.get("published_at"),
            data.get("category_id"),
        ),
    )
    conn.commit()


def get_cached_video(conn: sqlite3.Connection, video_id: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM video_analysis WHERE video_id = ?", (video_id,)
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["tags"] = json.loads(d["tags"]) if d["tags"] else []
    return d


# ── SEO Reports ───────────────────────────────────────────

def save_report(conn: sqlite3.Connection, data: dict) -> int:
    cur = conn.execute(
        """INSERT INTO seo_reports
           (topic, niche, transcript_hash, keywords, competition,
            titles, optimized_desc, optimized_tags, seo_score, model_used)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["topic"], data.get("niche"), data.get("transcript_hash"),
            json.dumps(data.get("keywords", [])),
            json.dumps(data.get("competition", {})),
            json.dumps(data.get("titles", [])),
            data.get("optimized_desc"),
            json.dumps(data.get("optimized_tags", [])),
            data.get("seo_score"),
            data.get("model_used"),
        ),
    )
    conn.commit()
    return cur.lastrowid


def get_reports(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM seo_reports ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    results = []
    for row in rows:
        d = dict(row)
        d["keywords"] = json.loads(d["keywords"]) if d["keywords"] else []
        d["competition"] = json.loads(d["competition"]) if d["competition"] else {}
        d["titles"] = json.loads(d["titles"]) if d["titles"] else []
        d["optimized_tags"] = json.loads(d["optimized_tags"]) if d["optimized_tags"] else []
        results.append(d)
    return results


# ── Rank Tracking (CON 3) ─────────────────────────────────

def save_rank(conn: sqlite3.Connection, video_id: str, keyword: str,
              position: Optional[int], search_depth: int = 50) -> None:
    conn.execute(
        "INSERT INTO rank_history (video_id, keyword, position, search_depth) VALUES (?, ?, ?, ?)",
        (video_id, keyword, position, search_depth),
    )
    conn.commit()


def get_rank_history(conn: sqlite3.Connection, video_id: str,
                     keyword: str = None, limit: int = 100) -> list[dict]:
    if keyword:
        rows = conn.execute(
            "SELECT * FROM rank_history WHERE video_id = ? AND keyword = ? ORDER BY checked_at DESC LIMIT ?",
            (video_id, keyword, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM rank_history WHERE video_id = ? ORDER BY checked_at DESC LIMIT ?",
            (video_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


# ── Performance Logging (CON 9) ───────────────────────────

def log_performance(conn: sqlite3.Connection, data: dict) -> int:
    cur = conn.execute(
        """INSERT INTO performance_log
           (video_id, niche, title_used, desc_length, tags_count,
            actual_ctr, actual_views_30d, seo_score, power_words_used)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.get("video_id"), data.get("niche"), data.get("title_used"),
            data.get("desc_length"), data.get("tags_count"),
            data.get("actual_ctr"), data.get("actual_views_30d"),
            data.get("seo_score"),
            json.dumps(data.get("power_words_used", [])),
        ),
    )
    conn.commit()
    return cur.lastrowid


def get_performance_history(conn: sqlite3.Connection, niche: str = None,
                            limit: int = 100) -> list[dict]:
    if niche:
        rows = conn.execute(
            "SELECT * FROM performance_log WHERE niche = ? ORDER BY logged_at DESC LIMIT ?",
            (niche, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM performance_log ORDER BY logged_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    results = []
    for row in rows:
        d = dict(row)
        d["power_words_used"] = json.loads(d["power_words_used"]) if d["power_words_used"] else []
        results.append(d)
    return results
