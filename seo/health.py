"""
Pre-flight health checks for the YouTube SEO Pipeline.
Validates all critical dependencies BEFORE the pipeline runs.
If anything is down, the pipeline halts and sends an email alert.
"""

import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class PipelineHaltError(RuntimeError):
    """Raised when pre-flight health checks fail and the pipeline must stop."""

    def __init__(self, failures: list[dict]):
        self.failures = failures
        names = ", ".join(f["name"] for f in failures)
        super().__init__(f"Pipeline halted — failed checks: {names}")


def check_youtube_api(api) -> tuple[bool, str]:
    """Validate YouTube Data API access with a minimal search call."""
    try:
        results = api.search_videos("test", max_results=1)
        if isinstance(results, list):
            return True, "YouTube API OK"
        return False, "YouTube API returned unexpected response"
    except RuntimeError as e:
        return False, f"YouTube API failed: {e}"
    except Exception as e:
        return False, f"YouTube API failed: {e}"


def check_openai(api_key: str) -> tuple[bool, str]:
    """Validate OpenAI API key by listing models (costs $0)."""
    if not api_key:
        return False, "OpenAI API key not set (OPENAI_API_KEY is empty)"
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        client.models.list()
        return True, "OpenAI API OK"
    except Exception as e:
        err = str(e)
        if "auth" in err.lower() or "api key" in err.lower() or "invalid" in err.lower():
            return False, f"OpenAI API key invalid or expired: {err[:120]}"
        return False, f"OpenAI API error: {err[:120]}"


def check_quota(conn) -> tuple[bool, str]:
    """Check if at least one YouTube API key has remaining quota."""
    from db import get_active_key
    from config import QUOTA_SWITCH_THRESHOLD
    key = get_active_key(conn, QUOTA_SWITCH_THRESHOLD)
    if not key:
        return False, "All YouTube API keys have exceeded daily quota"
    return True, "API quota available"


def run_health_checks(api, conn, require_llm: bool = True) -> dict:
    """
    Run all pre-flight checks.

    Args:
        api: YouTubeAPI instance.
        conn: SQLite connection.
        require_llm: If True, also check OpenAI (needed for optimize/full).

    Returns:
        {"healthy": bool, "checks": [...], "failures": [...], "timestamp": str}
    """
    checks = []
    failures = []

    # 1. YouTube API quota
    ok, msg = check_quota(conn)
    checks.append({"name": "YouTube API Quota", "ok": ok, "message": msg})
    if not ok:
        failures.append({"name": "YouTube API Quota", "message": msg,
                         "fix": "Add more API keys via `cli.py keys --add KEY` or wait for daily reset (midnight PT)"})

    # 2. YouTube API connectivity
    ok, msg = check_youtube_api(api)
    checks.append({"name": "YouTube API", "ok": ok, "message": msg})
    if not ok:
        failures.append({"name": "YouTube API", "message": msg,
                         "fix": "Check your API key validity at console.cloud.google.com and ensure YouTube Data API v3 is enabled"})

    # 3. OpenAI (only when LLM is needed)
    if require_llm:
        from config import OPENAI_API_KEY
        ok, msg = check_openai(OPENAI_API_KEY)
        checks.append({"name": "OpenAI LLM", "ok": ok, "message": msg})
        if not ok:
            failures.append({"name": "OpenAI LLM", "message": msg,
                             "fix": "Set a valid OPENAI_API_KEY environment variable or update config.py"})

    healthy = len(failures) == 0
    timestamp = datetime.now(timezone.utc).isoformat()

    if not healthy:
        logger.error(f"Health check FAILED: {len(failures)} issue(s) — {', '.join(f['name'] for f in failures)}")
    else:
        logger.info(f"Health check passed: {len(checks)} checks OK")

    return {
        "healthy": healthy,
        "checks": checks,
        "failures": failures,
        "timestamp": timestamp,
    }
