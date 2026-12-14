"""
Email alert system for the YouTube SEO Pipeline.
Sends Gmail SMTP notifications when critical dependencies fail.
"""

import logging
import smtplib
from datetime import datetime, timezone
from email.mime.text import MIMEText

from config import ALERT_EMAIL, ALERT_EMAIL_PASSWORD, ALERT_RECIPIENT, ALERT_ENABLED

logger = logging.getLogger(__name__)


def send_alert(subject: str, body: str) -> bool:
    """
    Send an email alert via Gmail SMTP.
    Returns True on success, False on failure. Never raises.
    """
    if not ALERT_ENABLED:
        logger.debug("Email alerts disabled (ALERT_ENABLED is not set)")
        return False

    if not ALERT_EMAIL or not ALERT_EMAIL_PASSWORD:
        logger.warning("Email alert skipped — credentials not configured. Set ALERT_EMAIL and ALERT_EMAIL_PASSWORD env vars.")
        return False

    try:
        msg = MIMEText(body, "plain")
        msg["Subject"] = subject
        msg["From"] = ALERT_EMAIL
        msg["To"] = ALERT_RECIPIENT

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
            server.login(ALERT_EMAIL, ALERT_EMAIL_PASSWORD)
            server.sendmail(ALERT_EMAIL, ALERT_RECIPIENT, msg.as_string())

        logger.info(f"Alert email sent to {ALERT_RECIPIENT}: {subject}")
        return True

    except Exception as e:
        logger.error(f"Failed to send alert email: {e}")
        return False


def send_health_alert(failures: list[dict]) -> bool:
    """
    Send a formatted health-check failure alert.

    Args:
        failures: List of dicts with keys: name, message, fix
    """
    count = len(failures)
    subject = f"[YT-SEO Pipeline] CRITICAL: {count} dependency check(s) failed"

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "YouTube SEO Pipeline — Health Check FAILED",
        f"Time: {timestamp}",
        f"Failed checks: {count}",
        "",
        "=" * 50,
    ]

    for i, f in enumerate(failures, 1):
        lines.extend([
            f"",
            f"[{i}] {f['name']}",
            f"    Error:  {f['message']}",
            f"    Fix:    {f.get('fix', 'Check logs for details')}",
        ])

    lines.extend([
        "",
        "=" * 50,
        "",
        "The pipeline has been HALTED to prevent garbage output.",
        "Fix the issues above and re-run the command.",
    ])

    return send_alert(subject, "\n".join(lines))
