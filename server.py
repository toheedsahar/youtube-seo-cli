"""
FastAPI server for the YouTube SEO Pipeline.
Serves the web dashboard and provides API endpoints.
"""

import json
import os
import sys

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import NICHES, LANGUAGES, SERVER_PORT, SERVER_HOST
from db import (
    init_db, add_api_key, get_all_keys, get_reports,
    get_cached_keywords_by_niche, log_performance, get_performance_history,
)
from seo.api import YouTubeAPI
from seo.health import PipelineHaltError


app = FastAPI(title="YouTube SEO Pipeline", version="1.0.0")

# Mount static files
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")

# Templates
templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

# Global db connection and API client — initialized on startup
_conn = None
_api = None


@app.on_event("startup")
def startup():
    global _conn, _api
    _conn = init_db()
    _api = YouTubeAPI(_conn)


@app.on_event("shutdown")
def shutdown():
    if _api:
        _api.close()


# ── Request Models ───────────────────────────────────────

class ResearchRequest(BaseModel):
    topic: str
    niche: str = ""
    max_keywords: int = 30
    language: str = "en"

class CompeteRequest(BaseModel):
    keyword: str
    language: str = "en"

class OptimizeRequest(BaseModel):
    topic: str
    niche: str = ""
    transcript: str = ""
    channel_name: str = ""
    video_type: str = "long"
    language: str = "en"

class ScoreRequest(BaseModel):
    title: str
    description: str = ""
    tags: list[str] = []
    primary_keyword: str = ""
    secondary_keywords: list[str] = []

class TrendsRequest(BaseModel):
    niche: str
    days: int = 30
    language: str = "en"

class FullRequest(BaseModel):
    topic: str
    niche: str = ""
    transcript: str = ""
    channel_name: str = ""
    language: str = "en"

class RankRequest(BaseModel):
    video_id: str
    keywords: list[str]
    search_depth: int = 50

class LogPerformanceRequest(BaseModel):
    video_id: str = ""
    niche: str = ""
    title_used: str = ""
    desc_length: int = 0
    tags_count: int = 0
    actual_ctr: float = 0.0
    actual_views_30d: int = 0
    seo_score: int = 0
    power_words_used: list[str] = []

class KeyAddRequest(BaseModel):
    key: str


# ── Dashboard ────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# ── API: Health Check ────────────────────────────────────

@app.get("/api/health")
async def api_health():
    from seo.health import run_health_checks
    health = run_health_checks(_api, _conn, require_llm=True)
    status_code = 200 if health["healthy"] else 503
    return JSONResponse(content={"status": "ok" if health["healthy"] else "unhealthy", **health}, status_code=status_code)


# ── API: Keyword Research ────────────────────────────────

@app.post("/api/research")
async def api_research(req: ResearchRequest):
    from seo.keywords import research_keywords
    try:
        keywords = research_keywords(
            _api, _conn, req.topic, niche=req.niche, max_suggestions=req.max_keywords, language=req.language
        )
        return {"status": "ok", "topic": req.topic, "count": len(keywords), "keywords": keywords[:req.max_keywords]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Competition Analysis ────────────────────────────

@app.post("/api/compete")
async def api_compete(req: CompeteRequest):
    from seo.competition import analyze_competition
    try:
        report = analyze_competition(_api, _conn, req.keyword, language=req.language)
        return {"status": "ok", "keyword": req.keyword, "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Optimize Metadata ───────────────────────────────

@app.post("/api/optimize")
async def api_optimize(req: OptimizeRequest):
    from seo.optimizer import full_optimize
    try:
        report = full_optimize(
            _api, _conn,
            topic=req.topic,
            niche=req.niche,
            transcript=req.transcript,
            channel_name=req.channel_name,
            video_type=req.video_type,
            language=req.language,
        )
        return {"status": "ok", "report": report}
    except PipelineHaltError as e:
        return JSONResponse(
            status_code=503,
            content={"status": "halted", "message": str(e), "failures": e.failures},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Score Metadata ──────────────────────────────────

@app.post("/api/score")
async def api_score(req: ScoreRequest):
    from seo.scorer import score_metadata
    try:
        report = score_metadata(
            title=req.title,
            description=req.description,
            tags=req.tags,
            primary_keyword=req.primary_keyword,
            secondary_keywords=req.secondary_keywords,
            api=_api,
        )
        return {"status": "ok", "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Trends ──────────────────────────────────────────

@app.post("/api/trends")
async def api_trends(req: TrendsRequest):
    from seo.trends import detect_trends
    niche_data = NICHES.get(req.niche, {})
    seeds = niche_data.get("seeds", [req.niche.lower()])
    try:
        report = detect_trends(_api, _conn, req.niche, seed_keywords=seeds, lookback_days=req.days, language=req.language)
        return {"status": "ok", "niche": req.niche, "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Full Pipeline ───────────────────────────────────

@app.post("/api/full")
async def api_full(req: FullRequest):
    from seo.optimizer import full_optimize
    try:
        report = full_optimize(
            _api, _conn,
            topic=req.topic,
            niche=req.niche,
            transcript=req.transcript,
            channel_name=req.channel_name,
            language=req.language,
        )
        return {"status": "ok", "report": report}
    except PipelineHaltError as e:
        return JSONResponse(
            status_code=503,
            content={"status": "halted", "message": str(e), "failures": e.failures},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Reports ─────────────────────────────────────────

@app.get("/api/reports")
async def api_reports(limit: int = 50):
    try:
        reports = get_reports(_conn, limit=limit)
        return {"status": "ok", "count": len(reports), "reports": reports}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/reports/{report_id}")
async def api_report_detail(report_id: int):
    try:
        reports = get_reports(_conn, limit=1000)
        for r in reports:
            if r.get("id") == report_id:
                return {"status": "ok", "report": r}
        raise HTTPException(status_code=404, detail="Report not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Key Management ─────────────────────────────────

@app.get("/api/keys")
async def api_keys_list():
    try:
        keys = get_all_keys(_conn)
        masked = []
        for k in keys:
            masked.append({
                "id": k["id"],
                "key_masked": k["key"][:10] + "..." + k["key"][-4:],
                "daily_usage": k["daily_usage"],
                "last_reset": k["last_reset"],
                "enabled": bool(k["enabled"]),
            })
        return {"status": "ok", "keys": masked}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/keys")
async def api_keys_add(req: KeyAddRequest):
    try:
        add_api_key(_conn, req.key)
        return {"status": "ok", "message": f"Added key: {req.key[:10]}...{req.key[-4:]}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Cached Keywords ────────────────────────────────

@app.get("/api/cache/keywords")
async def api_cached_keywords(niche: str = ""):
    try:
        if niche:
            keywords = get_cached_keywords_by_niche(_conn, niche)
        else:
            keywords = []
        return {"status": "ok", "count": len(keywords), "keywords": keywords}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Niches ──────────────────────────────────────────

@app.get("/api/niches")
async def api_niches():
    return {"status": "ok", "niches": list(NICHES.keys())}


# ── API: Quick Suggest ───────────────────────────────────

@app.get("/api/suggest")
async def api_suggest(q: str = ""):
    if not q or len(q) < 2:
        return {"status": "ok", "suggestions": []}
    try:
        suggestions = _api.get_suggestions(q)
        return {"status": "ok", "suggestions": suggestions}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Rank Tracking (CON 3) ─────────────────────────

@app.post("/api/rank")
async def api_rank(req: RankRequest):
    from seo.rank_tracker import track_ranking
    try:
        report = track_ranking(
            _api, _conn, req.video_id, req.keywords, search_depth=req.search_depth
        )
        return {"status": "ok", "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Performance Logging (CON 9) ───────────────────

@app.post("/api/log-performance")
async def api_log_performance(req: LogPerformanceRequest):
    try:
        row_id = log_performance(_conn, req.dict())
        return {"status": "ok", "id": row_id, "message": "Performance logged successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/performance")
async def api_performance(niche: str = "", limit: int = 100):
    try:
        history = get_performance_history(_conn, niche=niche or None, limit=limit)
        return {"status": "ok", "count": len(history), "history": history}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Languages ──────────────────────────────────────

@app.get("/api/languages")
async def api_languages():
    return {
        "status": "ok",
        "languages": {k: v["name"] for k, v in LANGUAGES.items()},
    }
