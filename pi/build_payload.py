#!/usr/bin/env python3
"""
Turn `docker inspect --format '{{json .}}'` output (one JSON object per line, on
stdin) into the TRMNL merge_variables payload for the Portainer dashboard.

Usage:  docker inspect $(docker ps -aq) --format '{{json .}}' \
          | build_payload.py <host_label> [display_tz]

Emits a single line of JSON: {"merge_variables": {...}} on stdout.
No third-party deps - stdlib only (works on a stock Raspberry Pi OS python3).
"""
import sys, json, re
from datetime import datetime, timezone

host = sys.argv[1] if len(sys.argv) > 1 else "docker"
display_tz = sys.argv[2] if len(sys.argv) > 2 else ""


def now_local():
    if display_tz:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(display_tz))
        except Exception:
            pass
    return datetime.now().astimezone()


def parse_ts(s):
    """Parse docker's RFC3339 nanosecond timestamps; None for the zero value."""
    if not s or s.startswith("0001"):
        return None
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    if "." in s:                       # trim nanoseconds -> microseconds
        head, frac = s.split(".", 1)
        m = re.match(r"(\d+)(.*)", frac)
        digits = (m.group(1) + "000000")[:6]
        s = head + "." + digits + m.group(2)
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def humanize(seconds):
    s = max(0, int(seconds))
    d, h, m = s // 86400, (s % 86400) // 3600, (s % 3600) // 60
    if d >= 2:    return f"{d}d"
    if s >= 3600: return f"{d * 24 + h}h"
    if s >= 60:   return f"{m}m"
    return f"{s}s"


now = datetime.now(timezone.utc)
containers = []
running = stopped = unhealthy = 0
stacks = set()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    o = json.loads(line)
    name = o.get("Name", "").lstrip("/")
    state_obj = o.get("State", {}) or {}
    state = state_obj.get("Status", "unknown")

    health = ""
    h = state_obj.get("Health")
    if isinstance(h, dict):
        health = h.get("Status", "") or ""

    labels = (o.get("Config", {}) or {}).get("Labels") or {}
    stack = (labels.get("com.docker.compose.project")
             or labels.get("io.portainer.stack.name") or "")
    if stack:
        stacks.add(stack)

    uptime = since = ""
    if state == "running":
        running += 1
        st = parse_ts(state_obj.get("StartedAt", ""))
        if st:
            uptime = humanize((now - st).total_seconds())
        if health == "unhealthy":
            unhealthy += 1
    else:
        stopped += 1
        fin = parse_ts(state_obj.get("FinishedAt", ""))
        if fin:
            since = "down " + humanize((now - fin).total_seconds())

    containers.append({"name": name, "state": state, "health": health,
                       "uptime": uptime, "since": since, "stack": stack})


def rank(c):
    if c["state"] != "running":      return (0, c["name"])
    if c["health"] == "unhealthy":   return (1, c["name"])
    return (2, c["name"])


containers.sort(key=rank)                      # problems first, then alphabetical
total = len(containers)
status = "Attention" if (stopped or unhealthy) else "Healthy"

print(json.dumps({"merge_variables": {
    "host": host,
    "status": status,
    "updated": now_local().strftime("%H:%M"),
    "running": running,
    "total": total,
    "stopped": stopped,
    "unhealthy": unhealthy,
    "stacks": len(stacks),
    "containers": containers,
}}))
