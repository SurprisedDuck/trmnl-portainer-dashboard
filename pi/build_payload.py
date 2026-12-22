#!/usr/bin/env python3
"""
Turn `docker inspect --format '{{json .}}'` output (one JSON object per line, on
stdin) into the TRMNL merge_variables payload for the Portainer dashboard.

Usage:  docker inspect $(docker ps -aq) --format '{{json .}}' \
          | build_payload.py <host_label> [display_tz]

Emits a single line of JSON: {"merge_variables": {...}} on stdout.
No third-party deps - stdlib only (works on a stock Raspberry Pi OS python3).
"""
import sys, json, re, os, time, shutil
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


def human_bytes(n):
    t = n / (1024 ** 4)
    if t >= 1:
        return f"{t:.1f} TB"
    g = n / (1024 ** 3)
    return f"{g:.0f} GB" if g >= 10 else f"{g:.1f} GB"


def host_stats():
    """Best-effort host CPU%/mem%/temp/disk for the Docker host. stdlib only."""
    out = {}
    # CPU% — sample /proc/stat twice
    try:
        def snap():
            with open("/proc/stat") as f:
                v = list(map(int, f.readline().split()[1:]))
            idle = v[3] + (v[4] if len(v) > 4 else 0)
            return sum(v), idle
        t1, i1 = snap(); time.sleep(0.3); t2, i2 = snap()
        dt, di = t2 - t1, i2 - i1
        if dt > 0:
            out["host_cpu"] = max(0, min(100, round((1 - di / dt) * 100)))
    except Exception:
        pass
    # Mem%
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                p = line.split(":")
                if len(p) == 2:
                    mem[p[0]] = int(p[1].split()[0])
        total = mem.get("MemTotal", 0)
        avail = mem.get("MemAvailable", mem.get("MemFree", 0))
        if total:
            out["host_mem"] = round((1 - avail / total) * 100)
    except Exception:
        pass
    # Temp (CPU thermal zone, millidegrees)
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            out["host_temp"] = round(int(f.read().strip()) / 1000)
    except Exception:
        pass
    # Disk — host root filesystem (holds /var/lib/docker)
    try:
        du = shutil.disk_usage("/")
        out["host_disk"] = round(du.used / du.total * 100)
        out["host_disk_used"] = human_bytes(du.used)
        out["host_disk_total"] = human_bytes(du.total)
    except Exception:
        pass
    # Uptime — seconds since boot, formatted like "11d 4h" / "4h 20m"
    try:
        with open("/proc/uptime") as f:
            up = float(f.read().split()[0])
        d, h, m = int(up // 86400), int((up % 86400) // 3600), int((up % 3600) // 60)
        out["host_uptime"] = f"{d}d {h}h" if d >= 1 else f"{h}h {m}m"
    except Exception:
        pass
    return out


now = datetime.now(timezone.utc)
containers = []
running = stopped = unhealthy = done = 0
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

    exit_code = state_obj.get("ExitCode", 0)
    restart_pol = ((o.get("HostConfig", {}) or {}).get("RestartPolicy", {}) or {}).get("Name", "")

    uptime = since = ""
    is_done = False
    if state == "running":
        running += 1
        st = parse_ts(state_obj.get("StartedAt", ""))
        if st:
            uptime = humanize((now - st).total_seconds())
        if health == "unhealthy":
            unhealthy += 1
    elif state == "exited" and exit_code == 0 and restart_pol in ("", "no", "on-failure"):
        # one-shot / init container that completed cleanly — not a failure. "on-failure" with
        # exit 0 is finished too (terminus-init-certificates-1 was shown as "down 93d").
        is_done = True
        done += 1
        fin = parse_ts(state_obj.get("FinishedAt", ""))
        since = "done " + humanize((now - fin).total_seconds()) if fin else "done"
    else:
        stopped += 1
        fin = parse_ts(state_obj.get("FinishedAt", ""))
        if fin:
            since = "down " + humanize((now - fin).total_seconds())

    containers.append({"name": name, "state": state, "health": health,
                       "uptime": uptime, "since": since, "stack": stack,
                       "done": is_done})


def rank(c):
    if c.get("done"):                return (3, c["name"])   # completed one-shots last
    if c["state"] != "running":      return (0, c["name"])   # genuine stops first
    if c["health"] == "unhealthy":   return (1, c["name"])
    return (2, c["name"])


containers.sort(key=rank)                      # problems first, then alphabetical
total = len(containers)
status = "Attention" if (stopped or unhealthy) else "Healthy"

payload = {
    "host": host,
    "status": status,
    "updated": now_local().strftime("%H:%M"),
    "running": running,
    "total": total,
    "stopped": stopped,
    "done": done,
    "unhealthy": unhealthy,
    "stacks": len(stacks),
    "containers": containers,
}
payload.update(host_stats())

print(json.dumps({"merge_variables": payload}))
