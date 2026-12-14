"""
CLI interface for the YouTube SEO Pipeline.

Usage:
    python cli.py research "python tutorial" --niche "Programming"
    python cli.py compete "ethical hacking course 2026"
    python cli.py optimize --topic "Etsy dropshipping guide" --niche "Digital Marketing"
    python cli.py score --title "..." --description "..." --tags "tag1,tag2,tag3"
    python cli.py trends --niche "Cyber Security"
    python cli.py full "dropshipping etsy" --niche "Digital Marketing"
    python cli.py serve --port 46404
"""

import argparse
import json
import sys
import os

# Add parent to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import NICHES, SERVER_PORT
from db import init_db
from seo.api import YouTubeAPI


def main():
    parser = argparse.ArgumentParser(
        description="YouTube SEO Pipeline — Keyword research, competition analysis, metadata optimization.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ── research ──────────────────────────────────────────
    p_research = subparsers.add_parser("research", help="Research keywords for a topic")
    p_research.add_argument("topic", help="Topic to research")
    p_research.add_argument("--niche", default="", help="Niche category")
    p_research.add_argument("--max", type=int, default=30, help="Max keywords to return")
    p_research.add_argument("--language", default="en", help="Language code (en, es, ar, de, fr)")
    p_research.add_argument("--json", action="store_true", help="Output as JSON")

    # ── compete ───────────────────────────────────────────
    p_compete = subparsers.add_parser("compete", help="Analyze competition for a keyword")
    p_compete.add_argument("keyword", help="Keyword to analyze")
    p_compete.add_argument("--json", action="store_true", help="Output as JSON")

    # ── optimize ──────────────────────────────────────────
    p_optimize = subparsers.add_parser("optimize", help="Generate optimized metadata")
    p_optimize.add_argument("--topic", required=True, help="Video topic")
    p_optimize.add_argument("--niche", default="", help="Niche category")
    p_optimize.add_argument("--transcript", default="", help="Path to transcript text file")
    p_optimize.add_argument("--channel", default="", help="Channel name")
    p_optimize.add_argument("--type", choices=["long", "short"], default="long", help="Video type")
    p_optimize.add_argument("--language", default="en", help="Language code (en, es, ar, de, fr)")
    p_optimize.add_argument("--json", action="store_true", help="Output as JSON")

    # ── score ─────────────────────────────────────────────
    p_score = subparsers.add_parser("score", help="Score existing metadata")
    p_score.add_argument("--title", required=True, help="Video title")
    p_score.add_argument("--description", default="", help="Video description")
    p_score.add_argument("--tags", default="", help="Comma-separated tags")
    p_score.add_argument("--keyword", default="", help="Primary keyword")
    p_score.add_argument("--json", action="store_true", help="Output as JSON")

    # ── trends ────────────────────────────────────────────
    p_trends = subparsers.add_parser("trends", help="Detect trending topics")
    p_trends.add_argument("--niche", required=True, help="Niche category")
    p_trends.add_argument("--days", type=int, default=30, help="Lookback period in days")
    p_trends.add_argument("--json", action="store_true", help="Output as JSON")

    # ── full ──────────────────────────────────────────────
    p_full = subparsers.add_parser("full", help="Full pipeline: research + compete + optimize + score")
    p_full.add_argument("topic", help="Video topic")
    p_full.add_argument("--niche", default="", help="Niche category")
    p_full.add_argument("--transcript", default="", help="Path to transcript file")
    p_full.add_argument("--channel", default="", help="Channel name")
    p_full.add_argument("--language", default="en", help="Language code (en, es, ar, de, fr)")
    p_full.add_argument("--json", action="store_true", help="Output as JSON")

    # ── rank ──────────────────────────────────────────────
    p_rank = subparsers.add_parser("rank", help="Track video ranking for keywords")
    p_rank.add_argument("--video", required=True, help="YouTube video ID")
    p_rank.add_argument("--keywords", required=True, help="Comma-separated keywords")
    p_rank.add_argument("--depth", type=int, default=50, help="Search depth (max 50)")
    p_rank.add_argument("--json", action="store_true", help="Output as JSON")

    # ── log ───────────────────────────────────────────────
    p_log = subparsers.add_parser("log", help="Log video performance for historical learning")
    p_log.add_argument("--video", required=True, help="YouTube video ID")
    p_log.add_argument("--niche", default="", help="Niche category")
    p_log.add_argument("--title", default="", help="Title used")
    p_log.add_argument("--ctr", type=float, default=0, help="Click-through rate (e.g. 8.5)")
    p_log.add_argument("--views", type=int, default=0, help="Views in first 30 days")
    p_log.add_argument("--score", type=int, default=0, help="SEO score")

    # ── check ─────────────────────────────────────────────
    p_check = subparsers.add_parser("check", help="Run pre-flight health checks on all dependencies")
    p_check.add_argument("--json", action="store_true", help="Output as JSON")

    # ── serve ─────────────────────────────────────────────
    p_serve = subparsers.add_parser("serve", help="Start the web dashboard")
    p_serve.add_argument("--port", type=int, default=SERVER_PORT, help="Port number")
    p_serve.add_argument("--host", default="127.0.0.1", help="Host address")

    # ── keys ──────────────────────────────────────────────
    p_keys = subparsers.add_parser("keys", help="Manage API keys")
    p_keys.add_argument("--add", help="Add a YouTube API key")
    p_keys.add_argument("--list", action="store_true", help="List all API keys")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Initialize database
    conn = init_db()

    if args.command == "serve":
        _cmd_serve(args)
        return

    if args.command == "keys":
        _cmd_keys(conn, args)
        return

    # All other commands need the YouTube API
    api = YouTubeAPI(conn)

    try:
        if args.command == "check":
            _cmd_check(api, conn, args)
        elif args.command == "research":
            _cmd_research(api, conn, args)
        elif args.command == "compete":
            _cmd_compete(api, conn, args)
        elif args.command == "optimize":
            _run_preflight(api, conn, require_llm=True)
            _cmd_optimize(api, conn, args)
        elif args.command == "score":
            _cmd_score(api, args)
        elif args.command == "trends":
            _cmd_trends(api, conn, args)
        elif args.command == "full":
            _run_preflight(api, conn, require_llm=True)
            _cmd_full(api, conn, args)
        elif args.command == "rank":
            _cmd_rank(api, conn, args)
        elif args.command == "log":
            _cmd_log(conn, args)
    except _PrefligthHalt:
        pass  # Already printed error and sent alert
    finally:
        api.close()


# ── Pre-flight Guard ─────────────────────────────────────

class _PrefligthHalt(Exception):
    """Internal signal — preflight failed, CLI should exit cleanly."""


def _run_preflight(api, conn, require_llm: bool = True):
    """Run health checks before pipeline commands. Halts on failure."""
    from seo.health import run_health_checks
    from seo.alerts import send_health_alert

    health = run_health_checks(api, conn, require_llm=require_llm)
    if health["healthy"]:
        return

    print(f"\n{'='*60}")
    print(f"  PIPELINE HALTED — {len(health['failures'])} dependency check(s) failed")
    print(f"{'='*60}")
    for f in health["failures"]:
        print(f"\n  [FAIL] {f['name']}")
        print(f"         {f['message']}")
        print(f"         Fix: {f.get('fix', 'Check logs')}")
    print()

    send_health_alert(health["failures"])
    raise _PrefligthHalt()


def _cmd_check(api, conn, args):
    """Run and display all health checks."""
    from seo.health import run_health_checks

    print(f"\nRunning health checks...")
    print("=" * 60)

    health = run_health_checks(api, conn, require_llm=True)

    for check in health["checks"]:
        status = "PASS" if check["ok"] else "FAIL"
        print(f"  [{status}] {check['name']}: {check['message']}")

    print(f"\n{'='*60}")
    if health["healthy"]:
        print(f"  All {len(health['checks'])} checks passed. Pipeline ready.")
    else:
        print(f"  {len(health['failures'])} check(s) FAILED. Pipeline will not run.")
        for f in health["failures"]:
            print(f"    Fix: {f.get('fix', 'Check logs')}")
    print()

    if args.json:
        print(json.dumps(health, indent=2))


# ── Command Handlers ──────────────────────────────────────

def _cmd_research(api, conn, args):
    from seo.keywords import research_keywords

    print(f"\nResearching keywords for: {args.topic}")
    if args.niche:
        print(f"Niche: {args.niche}")
    print("=" * 60)

    keywords = research_keywords(api, conn, args.topic, niche=args.niche, max_suggestions=args.max, language=args.language)

    if args.json:
        print(json.dumps(keywords[:args.max], indent=2, default=str))
        return

    print(f"\nFound {len(keywords)} keywords:\n")
    print(f"{'#':<4} {'Keyword':<45} {'Vol':<6} {'Comp':<5} {'Opp':<5}")
    print("-" * 70)
    for i, kw in enumerate(keywords[:args.max], 1):
        print(f"{i:<4} {kw['keyword'][:44]:<45} {kw.get('volume_estimate','?'):<6} "
              f"{kw.get('competition','?'):<5} {kw.get('opportunity','?'):<5}")


def _cmd_compete(api, conn, args):
    from seo.competition import analyze_competition

    print(f"\nAnalyzing competition for: {args.keyword}")
    print("=" * 60)

    report = analyze_competition(api, conn, args.keyword)

    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return

    print(f"\nDifficulty: {report['difficulty']}/100 ({report['difficulty_label']})")
    print(f"\nScore Breakdown:")
    for factor, score in report.get("scores", {}).items():
        bar = "#" * (score // 5) + "-" * (20 - score // 5)
        print(f"  {factor:<15} [{bar}] {score}/100")

    stats = report.get("stats", {})
    print(f"\nStats:")
    print(f"  Avg views:      {stats.get('avg_views', 0):,}")
    print(f"  Avg subscribers: {stats.get('avg_subs', 0):,}")
    print(f"  Avg age:         {stats.get('avg_age_days', 0)} days")

    print(f"\nContent Gaps:")
    for gap in report.get("content_gaps", []):
        print(f"  -> {gap}")

    print(f"\nTop Competitors:")
    for c in report.get("top_competitors", [])[:5]:
        print(f"  - {c['title'][:50]}  ({c['views']:,} views, {c['subscribers']:,} subs)")

    print(f"\nRecommendation: {report.get('recommendation', '')}")


def _cmd_optimize(api, conn, args):
    from seo.optimizer import full_optimize

    transcript = ""
    if args.transcript and os.path.exists(args.transcript):
        with open(args.transcript, "r", encoding="utf-8") as f:
            transcript = f.read()

    print(f"\nOptimizing metadata for: {args.topic}")
    print("Running: research -> compete -> generate -> score -> improve")
    print("=" * 60)

    report = full_optimize(
        api, conn,
        topic=args.topic,
        niche=args.niche,
        transcript=transcript,
        channel_name=args.channel,
        video_type=args.type,
        language=args.language,
    )

    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return

    _print_optimization_report(report)


def _cmd_score(api, args):
    from seo.scorer import score_metadata

    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []

    report = score_metadata(
        title=args.title,
        description=args.description,
        tags=tags,
        primary_keyword=args.keyword,
        api=api,
    )

    if args.json:
        print(json.dumps(report, indent=2))
        return

    print(f"\nSEO Score: {report['total_score']}/100 (Grade: {report['grade']})")
    print(f"\nBreakdown:")
    for factor, data in report["breakdown"].items():
        bar = "#" * (data["score"] // 5) + "-" * (20 - data["score"] // 5)
        print(f"  {factor:<15} [{bar}] {data['score']}/100 (weight: {data['weight']:.0%})")

    if report["suggestions"]:
        print(f"\nSuggestions:")
        for s in report["suggestions"]:
            print(f"  -> {s}")


def _cmd_trends(api, conn, args):
    from seo.trends import detect_trends

    niche_data = NICHES.get(args.niche, {})
    seeds = niche_data.get("seeds", [args.niche.lower()])

    print(f"\nDetecting trends in: {args.niche}")
    print(f"Lookback: {args.days} days")
    print("=" * 60)

    report = detect_trends(api, conn, args.niche, seed_keywords=seeds, lookback_days=args.days)

    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return

    print(f"\nAnalyzed {report['total_videos_analyzed']} videos")

    print(f"\nTrending Keywords:")
    for i, tk in enumerate(report.get("trending_keywords", [])[:15], 1):
        print(f"  {i}. {tk['keyword']} (velocity: {tk['avg_view_velocity']:,}/day, {tk['video_count']} videos)")

    if report.get("rising_keywords"):
        print(f"\nRising Keywords:")
        for rk in report["rising_keywords"][:10]:
            print(f"  ^ {rk['keyword']} ({rk['trend']})")

    print(f"\nTop Trending Videos:")
    for v in report.get("top_trending_videos", [])[:5]:
        print(f"  - {v['title'][:50]}  ({v['views']:,} views in {v['days_old']}d = {v['velocity']:,}/day)")

    print(f"\n{report.get('recommendation', '')}")


def _cmd_full(api, conn, args):
    from seo.optimizer import full_optimize

    transcript = ""
    if args.transcript and os.path.exists(args.transcript):
        with open(args.transcript, "r", encoding="utf-8") as f:
            transcript = f.read()

    print(f"\n{'='*60}")
    print(f"  FULL SEO PIPELINE")
    print(f"  Topic: {args.topic}")
    if args.niche:
        print(f"  Niche: {args.niche}")
    print(f"{'='*60}")

    print("\n[1/5] Researching keywords...")
    print("[2/5] Analyzing competition...")
    print("[3/5] Generating metadata via GPT-4o...")
    print("[4/5] Scoring metadata...")
    print("[5/5] Auto-improving if needed...")

    report = full_optimize(
        api, conn,
        topic=args.topic,
        niche=args.niche,
        transcript=transcript,
        channel_name=args.channel,
        language=args.language,
    )

    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return

    _print_optimization_report(report)


def _cmd_rank(api, conn, args):
    from seo.rank_tracker import track_ranking

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        print("No keywords provided.")
        return

    print(f"\nTracking rankings for video: {args.video}")
    print(f"Keywords: {', '.join(keywords)}")
    print(f"Search depth: {args.depth}")
    print("=" * 60)

    report = track_ranking(api, conn, args.video, keywords, search_depth=args.depth)

    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return

    print(f"\nResults ({report['keywords_found']}/{report['keywords_checked']} found):")
    if report.get("average_position"):
        print(f"Average position: #{report['average_position']}")

    for r in report["results"]:
        if r["found"]:
            trend_icon = {"improving": "^", "declining": "v", "stable": "=", "new": "*"}.get(r["trend"], "?")
            print(f"  [{trend_icon}] \"{r['keyword']}\" — #{r['position']} (trend: {r['trend']})")
        else:
            print(f"  [x] \"{r['keyword']}\" — Not in top {r['search_depth']}")

    print(f"\n{report.get('summary', '')}")


def _cmd_log(conn, args):
    from db import log_performance

    data = {
        "video_id": args.video,
        "niche": args.niche,
        "title_used": args.title,
        "actual_ctr": args.ctr,
        "actual_views_30d": args.views,
        "seo_score": args.score,
    }

    row_id = log_performance(conn, data)
    print(f"\nPerformance logged (ID: {row_id})")
    print(f"  Video: {args.video}")
    if args.niche:
        print(f"  Niche: {args.niche}")
    if args.title:
        print(f"  Title: {args.title}")
    if args.ctr:
        print(f"  CTR: {args.ctr}%")
    if args.views:
        print(f"  Views (30d): {args.views:,}")
    if args.score:
        print(f"  SEO Score: {args.score}")
    print("\nThis data will be used to improve future metadata generation.")


def _cmd_serve(args):
    import uvicorn
    print(f"\nStarting YouTube SEO Dashboard on http://{args.host}:{args.port}")
    uvicorn.run("server:app", host=args.host, port=args.port, reload=False)


def _cmd_keys(conn, args):
    from db import add_api_key, get_all_keys

    if args.add:
        add_api_key(conn, args.add)
        print(f"Added API key: {args.add[:10]}...{args.add[-4:]}")

    if args.list or not args.add:
        keys = get_all_keys(conn)
        if not keys:
            print("No API keys configured.")
            return
        print(f"\n{'#':<4} {'Key':<40} {'Usage':<10} {'Status'}")
        print("-" * 65)
        for i, k in enumerate(keys, 1):
            masked = k["key"][:10] + "..." + k["key"][-4:]
            status = "active" if k["enabled"] else "disabled"
            print(f"{i:<4} {masked:<40} {k['daily_usage']:<10} {status}")


# ── Display Helpers ───────────────────────────────────────

def _print_optimization_report(report):
    print(f"\n{'='*60}")
    print(f"  SEO SCORE: {report['seo_score']}/100 (Grade: {report['grade']})")
    if report.get("auto_improved"):
        print(f"  (Auto-improved from initial score)")
    print(f"{'='*60}")

    print(f"\nBest Title:")
    print(f"  {report['best_title']}")

    if len(report.get("titles", [])) > 1:
        print(f"\nAlternative Titles:")
        for t in report["titles"][1:]:
            print(f"  - {t}")

    print(f"\nDescription (first 300 chars):")
    desc = report.get("description", "")
    print(f"  {desc[:300]}{'...' if len(desc) > 300 else ''}")

    print(f"\nTags ({len(report.get('tags', []))}):")
    tags = report.get("tags", [])
    print(f"  {', '.join(tags[:15])}")
    if len(tags) > 15:
        print(f"  ... and {len(tags) - 15} more")

    if report.get("hashtags"):
        print(f"\nHashtags: {' '.join(report['hashtags'])}")

    comp = report.get("competition", {})
    if comp:
        print(f"\nCompetition: {comp.get('difficulty', '?')}/100 ({comp.get('difficulty_label', '?')})")

    print(f"\nPrimary Keyword: {report.get('primary_keyword', '?')}")

    kws = report.get("keywords", [])
    if kws:
        print(f"\nTop Keywords ({len(kws)}):")
        for kw in kws[:8]:
            print(f"  - {kw['keyword']} (opp: {kw.get('opportunity', '?')}, comp: {kw.get('competition', '?')})")

    if report.get("suggestions"):
        print(f"\nRemaining Suggestions:")
        for s in report["suggestions"][:5]:
            print(f"  -> {s}")

    print()


if __name__ == "__main__":
    main()
