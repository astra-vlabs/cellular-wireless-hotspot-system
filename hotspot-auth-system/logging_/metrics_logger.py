import logging
import os
from datetime import datetime, timedelta

from db import get_db
from settings import load_config

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"


def _parse(ts):
    return datetime.strptime(ts.split(".")[0], DATETIME_FMT)

_file_logger = None


def _get_file_logger():
    global _file_logger
    if _file_logger is None:
        cfg = load_config()
        logger = logging.getLogger("hotspot")
        logger.setLevel(logging.INFO)
        handler = logging.FileHandler(
            os.path.join(cfg["data"]["logs_dir"], "system.log"), encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
        logger.addHandler(logging.StreamHandler())
        _file_logger = logger
    return _file_logger


def log_event(event_type, message, ip_address=None):
    db = get_db()
    db.execute(
        "INSERT INTO events (event_type, message, ip_address) VALUES (?, ?, ?)",
        (event_type, message, ip_address),
    )
    db.commit()
    _get_file_logger().info("[%s] %s%s", event_type, message, f" ({ip_address})" if ip_address else "")


def log_login_success(username, ip_address):
    log_event("login_success", f"User '{username}' authenticated", ip_address)


def log_login_failure(username, ip_address):
    log_event("login_failure", f"Failed login attempt for '{username}'", ip_address)


def log_session_end(username, ip_address, reason):
    log_event("session_end", f"Session for '{username}' ended ({reason})", ip_address)


def log_system(message):
    log_event("system", message)


def recent_events(limit=200):
    db = get_db()
    rows = db.execute(
        "SELECT * FROM events ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def session_history(limit=200):
    db = get_db()
    rows = db.execute(
        "SELECT * FROM sessions ORDER BY session_start DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def summary_stats():
    db = get_db()
    total_sessions = db.execute("SELECT COUNT(*) c FROM sessions").fetchone()["c"]
    active_sessions = db.execute("SELECT COUNT(*) c FROM sessions WHERE active = 1").fetchone()["c"]
    failed_logins = db.execute(
        "SELECT COUNT(*) c FROM events WHERE event_type = 'login_failure'"
    ).fetchone()["c"]
    avg_minutes = db.execute(
        """
        SELECT AVG((julianday(COALESCE(session_end, datetime('now'))) - julianday(session_start)) * 1440) a
        FROM sessions
        """
    ).fetchone()["a"]
    return {
        "total_sessions": total_sessions,
        "active_sessions": active_sessions,
        "failed_logins": failed_logins,
        "avg_session_minutes": round(avg_minutes, 1) if avg_minutes else 0,
    }


def sessions_per_day(days=14):
    db = get_db()
    rows = db.execute(
        """
        SELECT date(session_start) d, COUNT(*) c
        FROM sessions
        WHERE session_start >= datetime('now', ?)
        GROUP BY d
        """,
        (f"-{days} days",),
    ).fetchall()
    counts = {r["d"]: r["c"] for r in rows}

    today = datetime.now().date()
    series = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        key = day.isoformat()
        series.append({"date": key, "label": day.strftime("%b %d"), "count": counts.get(key, 0)})
    return series


def logins_per_day(days=14):
    db = get_db()
    rows = db.execute(
        """
        SELECT date(created_at) d, event_type, COUNT(*) c
        FROM events
        WHERE event_type IN ('login_success', 'login_failure')
          AND created_at >= datetime('now', ?)
        GROUP BY d, event_type
        """,
        (f"-{days} days",),
    ).fetchall()
    success = {}
    failure = {}
    for r in rows:
        target = success if r["event_type"] == "login_success" else failure
        target[r["d"]] = r["c"]

    today = datetime.now().date()
    series = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        key = day.isoformat()
        series.append(
            {
                "date": key,
                "label": day.strftime("%b %d"),
                "success": success.get(key, 0),
                "failure": failure.get(key, 0),
            }
        )
    return series


def end_reason_breakdown():
    db = get_db()
    rows = db.execute(
        """
        SELECT COALESCE(end_reason, 'active') reason, COUNT(*) c
        FROM sessions
        WHERE active = 0
        GROUP BY reason
        ORDER BY c DESC
        """
    ).fetchall()
    return [{"reason": r["reason"], "count": r["c"]} for r in rows]


def hourly_activity():
    db = get_db()
    rows = db.execute(
        """
        SELECT CAST(strftime('%H', session_start) AS INTEGER) h, COUNT(*) c
        FROM sessions
        GROUP BY h
        """
    ).fetchall()
    counts = {r["h"]: r["c"] for r in rows}
    return [{"hour": h, "count": counts.get(h, 0)} for h in range(24)]


def weekday_hour_heatmap():
    """Session starts bucketed by day-of-week x hour-of-day, for spotting usage patterns."""
    db = get_db()
    rows = db.execute(
        """
        SELECT CAST(strftime('%w', session_start) AS INTEGER) dow,
               CAST(strftime('%H', session_start) AS INTEGER) h,
               COUNT(*) c
        FROM sessions
        GROUP BY dow, h
        """
    ).fetchall()
    grid = {(r["dow"], r["h"]): r["c"] for r in rows}
    day_labels = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    max_count = max([r["c"] for r in rows], default=0)
    return {
        "days": day_labels,
        "hours": list(range(24)),
        "cells": [[grid.get((dow, h), 0) for h in range(24)] for dow in range(7)],
        "max": max_count,
    }


def session_duration_stats():
    db = get_db()
    rows = db.execute(
        """
        SELECT (julianday(COALESCE(session_end, datetime('now'))) - julianday(session_start)) * 1440 minutes
        FROM sessions
        """
    ).fetchall()
    durations = sorted(r["minutes"] for r in rows if r["minutes"] is not None)
    if not durations:
        return {"avg": 0, "median": 0, "min": 0, "max": 0, "buckets": []}

    n = len(durations)
    median = durations[n // 2] if n % 2 else (durations[n // 2 - 1] + durations[n // 2]) / 2

    bucket_edges = [(0, 5), (5, 15), (15, 30), (30, 60), (60, 180), (180, None)]
    bucket_labels = ["<5m", "5-15m", "15-30m", "30-60m", "1-3h", "3h+"]
    buckets = []
    for (lo, hi), label in zip(bucket_edges, bucket_labels):
        count = sum(1 for d in durations if d >= lo and (hi is None or d < hi))
        buckets.append({"label": label, "count": count})

    return {
        "avg": round(sum(durations) / n, 1),
        "median": round(median, 1),
        "min": round(durations[0], 1),
        "max": round(durations[-1], 1),
        "buckets": buckets,
    }


def peak_concurrent_sessions():
    db = get_db()
    rows = db.execute(
        "SELECT session_start, session_end FROM sessions"
    ).fetchall()

    events = []
    for r in rows:
        events.append((_parse(r["session_start"]), 1))
        end = _parse(r["session_end"]) if r["session_end"] else datetime.now()
        events.append((end, -1))

    events.sort(key=lambda e: (e[0], -e[1]))
    running = 0
    peak = 0
    peak_at = None
    for ts, delta in events:
        running += delta
        if running > peak:
            peak = running
            peak_at = ts
    return {"peak": peak, "peak_at": peak_at.strftime(DATETIME_FMT) if peak_at else None}


def top_users(limit=5):
    db = get_db()
    rows = db.execute(
        """
        SELECT username,
               COUNT(*) session_count,
               SUM((julianday(COALESCE(session_end, datetime('now'))) - julianday(session_start)) * 1440) total_minutes
        FROM sessions
        GROUP BY username
        ORDER BY session_count DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "username": r["username"],
            "session_count": r["session_count"],
            "total_minutes": round(r["total_minutes"], 1) if r["total_minutes"] else 0,
        }
        for r in rows
    ]


def top_failed_login_targets(limit=5):
    db = get_db()
    rows = db.execute(
        """
        SELECT message, COUNT(*) c, MAX(created_at) last_seen
        FROM events
        WHERE event_type = 'login_failure'
        GROUP BY message
        ORDER BY c DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [{"message": r["message"], "count": r["c"], "last_seen": r["last_seen"]} for r in rows]


def new_users_per_day(days=14):
    db = get_db()
    rows = db.execute(
        """
        SELECT date(created_at) d, COUNT(*) c
        FROM users
        WHERE created_at >= datetime('now', ?)
        GROUP BY d
        """,
        (f"-{days} days",),
    ).fetchall()
    counts = {r["d"]: r["c"] for r in rows}

    today = datetime.now().date()
    series = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        key = day.isoformat()
        series.append({"date": key, "label": day.strftime("%b %d"), "count": counts.get(key, 0)})
    return series


def analytics_overview(days=14):
    return {
        "days": days,
        "sessions_per_day": sessions_per_day(days),
        "logins_per_day": logins_per_day(days),
        "new_users_per_day": new_users_per_day(days),
        "end_reason_breakdown": end_reason_breakdown(),
        "hourly_activity": hourly_activity(),
        "weekday_hour_heatmap": weekday_hour_heatmap(),
        "duration_stats": session_duration_stats(),
        "peak_concurrent": peak_concurrent_sessions(),
        "top_users": top_users(),
        "top_failed_login_targets": top_failed_login_targets(),
    }
