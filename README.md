# TRMNL Portainer Dashboard

A native e-ink dashboard for the **Docker / Portainer** host on your Raspberry Pi.
Shows **how many containers are running**, a **status strip**
(one pip per container), and a **per-container list** with state, health
(`healthy` / `unhealthy`), uptime and the **Portainer stack** each belongs to.
Set in **Inter** for a clean, modern look, and it **scales as you add containers**
(see [Scaling](#scaling-with-your-stack)).

A tiny script on the Pi reads the **local Docker daemon** (the same data Portainer
shows — it just reads the same socket) every 15 minutes and **pushes** a small JSON
payload to a TRMNL *private plugin*, which renders it. Outbound-only — nothing about
the Pi is exposed to the internet, and no Portainer API token is needed.

```
  Pi Docker daemon ──▶ push-portainer.sh ──(POST every 15 min via cron)──▶ TRMNL cloud ──▶ e-ink device
   (docker inspect)     build_payload.py                                    private plugin   your dashboard
```

### What it looks like

**Healthy** — everything up:

![Portainer dashboard — healthy](preview/preview.png)

**Attention** — a stopped + an unhealthy container (problems sort to the top):

![Portainer dashboard — attention](preview/preview_alert.png)

---

## Scaling with your stack

The layout is built to stay readable as you add containers — verified by rendering the
real template against an 18-container host:

![Portainer dashboard — 18 containers](preview/preview_many.png)

What changes automatically:

- **Single → two columns.** Past 11 containers the list flows into two columns; the
  stack sub-labels drop so every row stays one compact line and fits above the title bar.
- **Problems always win.** Non-running and unhealthy containers sort to the top, so even
  when the list is capped you see the ones that matter first.
- **Hard cap with a tail.** The Full view shows up to 22 rows, then a `+N more` line;
  long names ellipsize instead of overflowing. The status-pip strip hides past 24
  (the count + tallies still tell the story). Half/Quadrant views cap lower to fit.

No configuration needed — add or remove a container and the next push adapts.

## Why Docker-direct (and not the Portainer API)?

Portainer is just a UI over the Docker socket, so reading `docker` locally gives the
**identical** data — container state, health, uptime, and the compose/stack labels —
with **zero extra setup**: no API token to generate, rotate or have expire, and no
self-signed-cert handling. For a single-node host it's the lower-maintenance choice.
If you ever want the real Portainer API instead (e.g. to aggregate multiple remote
endpoints), see [Swapping to the Portainer API](#swapping-to-the-portainer-api).

## Files

| File | Goes where |
|------|------------|
| `trmnl-plugin-markup.html` | Pasted into the plugin's **Markup → Full** field |
| `trmnl-markup-half-vertical.html` | → the **Half Vertical** markup field |
| `trmnl-markup-half-horizontal.html` | → the **Half Horizontal** markup field |
| `trmnl-markup-quadrant.html` | → the **Quadrant** markup field |
| `pi/push-portainer.sh` | Installed on the Pi at `/opt/trmnl-portainer/` (run by cron) |
| `pi/build_payload.py` | Installed alongside it — turns `docker inspect` JSON into the payload |
| `sample-payload.json` | Sample data (healthy) for testing the design before wiring the Pi |
| `sample-payload-alert.json` | Sample data (a stopped + unhealthy container) |
| `test-webhook.sh` | One-shot curl to push a sample payload to your plugin |
| `preview/` | Local browser preview of the layout (open `index.html`) |

## Prerequisites

- A TRMNL account + device (or the web mirror) at <https://usetrmnl.com>.
- SSH access to the Pi (`pi@<pi-ip>`), which is where Portainer/Docker runs.
  `python3`, `jq` and `curl` are already present; passwordless `sudo` is configured.

---

## Setup

### 1 · Create the TRMNL private plugin
1. TRMNL dashboard → **Plugins** → **Private Plugin** → **Add New**.
2. Name it `Portainer`. **Strategy: Webhook**.
3. Save, open its settings and **copy the Webhook URL** —
   `https://usetrmnl.com/api/custom_plugins/abc123…`.

### 2 · Paste the markup
Paste [`trmnl-plugin-markup.html`](trmnl-plugin-markup.html) into the **Full** field
(and the three `trmnl-markup-*.html` files into their matching fields if you'll use
this in a split playlist). Save.

### 3 · Test the design (before touching the Pi)
```bash
./test-webhook.sh 'https://usetrmnl.com/api/custom_plugins/abc123…'
./test-webhook.sh 'https://usetrmnl.com/api/custom_plugins/abc123…' sample-payload-alert.json
```
Force-refresh the device (button) or open the web mirror — you should see the mock
dashboard above. Tweak the markup now if you want; re-run to preview.

### 4 · Install the pusher on the Pi
The two scripts are already staged at `/opt/trmnl-portainer/` (from the build). To
(re)install from this repo:
```bash
scp pi/push-portainer.sh pi/build_payload.py pi@<pi-ip>:/tmp/
ssh pi@<pi-ip> '
  sudo mkdir -p /opt/trmnl-portainer &&
  sudo cp /tmp/push-portainer.sh /tmp/build_payload.py /opt/trmnl-portainer/ &&
  sudo chmod +x /opt/trmnl-portainer/push-portainer.sh'
```

### 5 · Store the webhook URL (as a root-only secret)
```bash
ssh pi@<pi-ip> "printf '%s' 'https://usetrmnl.com/api/custom_plugins/abc123…' \
  | sudo tee /etc/trmnl-portainer-webhook >/dev/null && sudo chmod 600 /etc/trmnl-portainer-webhook"
```
Test a real push (gathers live Docker data → posts to TRMNL):
```bash
ssh pi@<pi-ip> 'sudo /opt/trmnl-portainer/push-portainer.sh'
# -> [2026-06-01 21:59:00] pushed: 7/7 running, 0 unhealthy, 0 stopped
```

### 6 · Schedule it (cron, every 15 min)
Install into **root's** crontab so `docker` works without `sudo`:
```bash
ssh pi@<pi-ip> 'sudo bash -c "(crontab -l 2>/dev/null | grep -v trmnl-portainer; \
  echo \"*/15 * * * * /opt/trmnl-portainer/push-portainer.sh >> /var/log/trmnl-portainer.log 2>&1\") | crontab -"'
```
This pushes every 15 minutes. Keep it ≥ 5 min (TRMNL free tier = 12 pushes/hour).

### 7 · Put it on the device
On the TRMNL plugin, add it to a playlist (or make it the only plugin) and set the
**refresh rate to ~15 min** so the redraw lines up with the push cadence. Done.

---

## Configuration

`push-portainer.sh` reads these env vars (all optional):

| Var | Default | Purpose |
|-----|---------|---------|
| `TRMNL_PORTAINER_WEBHOOK` | *(reads `/etc/trmnl-portainer-webhook`)* | the plugin Webhook URL |
| `PORTAINER_HOST` | `hostname` (`rpdocker`) | the label shown in the header / title bar |
| `DISPLAY_TZ` | `Europe/Berlin` | timezone for the "Updated HH:MM" stamp (Pi itself is on `Europe/London`) |

To override one from cron, prefix the command, e.g.
`... DISPLAY_TZ=Europe/London /opt/trmnl-portainer/push-portainer.sh ...`.

## How the display maps to your containers

- **`running` / `total`** — the big count and the status strip (filled pip = running,
  hollow = stopped). **`stopped` / `unhealthy`** — the left-column tallies.
- **`stacks`** — count of distinct Portainer / compose projects
  (`com.docker.compose.project`). On your Pi `pihole` + `unbound` share the `pihole`
  stack, so 7 containers = 6 stacks. A container whose stack name differs from its own
  name shows the stack as a small sub-label (e.g. `unbound` → `pihole`).
- **Per-container badge** — `OK` (running, healthcheck passing), `UP` (running, no
  healthcheck), `UNHEALTHY` (inverted), or the state (`EXITED`, `RESTARTING`, …) for
  anything not running. Non-running and unhealthy containers sort to the top.
- **`status`** — `Attention` if anything is stopped or unhealthy, else `Healthy`
  (drives the `ALL HEALTHY` vs `ATTENTION` badge).

## Customizing

- **Header / title** — set `PORTAINER_HOST`, or edit the `title_bar` in the markup.
- **Font** — each markup file opens with a `<style>` block that points TRMNL's font
  variables at **Inter** (bundled by TRMNL, so it renders on the device). Swap in another
  bundled family — e.g. `"NicoClean"` for the default slab look, or a pixel font like
  `"BlockKie"` — by editing those `--…-font-family` values.
- **Column / cap tuning** — in `trmnl-plugin-markup.html`, the `> 11` test switches to
  two columns and `cap = 22` bounds the list; adjust both to taste.
- **Faster/slower updates** — change `*/15` in the crontab; match the device refresh.
- **Hide stopped/exited noise** (e.g. one-shot containers) — filter in
  `build_payload.py` where it iterates, e.g. skip `name`s in a denylist.
- **Different status words** — the markup treats `healthy` as OK and `unhealthy` as an
  alert; any non-`running` state renders as an inverted badge.

## Swapping to the Portainer API

If you later want to pull from Portainer instead of the local socket (Portainer CE API
is on `https://<pi-ip>:9443`): create an API token (Portainer → *My account →
API tokens*), then replace the `docker inspect …` line in `push-portainer.sh` with a
call to `GET /api/endpoints/{id}/docker/containers/json?all=1` (header
`X-API-Key: <token>`, `curl -k` for the self-signed cert) and adapt `build_payload.py`
to that JSON shape (it's the Docker API container list — very close to `inspect`).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No webhook URL` | `/etc/trmnl-portainer-webhook` missing/empty, or `TRMNL_PORTAINER_WEBHOOK` unset. Re-do step 5. |
| Empty / unchanged screen | Run `sudo /opt/trmnl-portainer/push-portainer.sh` by hand and read the output. Confirm the Webhook URL is exact. |
| `permission denied` on docker | The script auto-uses `sudo docker` when not in the `docker` group; ensure the cron line runs as **root** (step 6). |
| Wrong time in "Updated" | Set `DISPLAY_TZ` (the Pi's own clock is `Europe/London`). |
| `429` in the log | Pushing too often — raise the interval to ≥ 5 min. |
| Numbers but no styling | Make sure the markup went into the **Full** field of a **Webhook** plugin (not Polling). |

## References

- [TRMNL — Private Plugins](https://help.trmnl.com/en/articles/9510536-private-plugins)
- [TRMNL — Webhooks API](https://docs.trmnl.com/go/private-plugins/webhooks)
- [TRMNL — Screen Templating / framework](https://docs.trmnl.com/go/private-plugins/templates)
- [Portainer API](https://docs.portainer.io/api/access) · [Docker `inspect` format](https://docs.docker.com/reference/cli/docker/inspect/)

## License

[MIT](LICENSE) © Jannik Theiss
