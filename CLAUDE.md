# av_control

The `remote` container (remote.bix.computer, port 3016): FastAPI behind Access
driving an Onkyo TX-SR3100 over IR (ESP32 ATOM Lite serial modem), the Shield
over network ADB, and Steam launches. Codes, wiring, placement and test
history are in `README.md`; this file is how to work on it.

## Layout notes

- `firmware/`: serial IR modem that knows nothing about the amp (protocol at
  the top of `firmware/src/main.cpp`). Matt may rewrite it in Rust; keep the
  line protocol identical so the service doesn't change.
- `service/commands.py` is the only place that knows amp codes. `modem.py`
  waits for every reply: an unacknowledged send raises, never returns quietly.
- `service/apps.py`: the page only ever names a key, action, package or
  direction; every shell string is built server-side. Keep it that way.
  A media session's play state is stale, so it's never shown.
- `amp-ir.yaml`: ESPHome config from the 2026-10-29 capture work. Not what's
  flashed now; kept for capturing codes with `dump: all` if ever needed.

## Commands

- Tests: `cd service && docker build --target test .` (the compose build runs
  them too).
- Firmware build: `./pio.sh run`; flash: `docker compose stop remote` (from
  `bix-infra/`), then `sg dialout -c "./pio.sh run -t upload"`, then
  `docker compose up -d remote`. PlatformIO's toolchain lives in `.pio-core/`.
- Deploy: from `bix-infra/`, `docker compose build remote && docker compose up
  -d remote`; check `curl -s http://127.0.0.1:3016/healthz` (pings the ESP).
- Re-approve the Shield ADB key (e.g. after a Shield reset): wake the Shield,
  put the amp on BD/DVD, run `docker compose exec -T remote python -c "import
  config, shield; print(shield.Shield(config.SHIELD_ADDR, config.ADB_KEY).pair(90))"`
  and accept the prompt on the TV.

## Outside the repo

- ADB key: `~/.config/bix/remote-adb/` (mounted :ro), the container's own key.
- Steam launch-only token: `~/.config/bix/remote-launch-token` (mounted :ro).
  deploy-api refuses it on every route but launch (see `bix-infra/SECURITY.md`):
  never give this container the dashboard's deploy token.
- Agent tokens (host-only `/api/agent/...`, `service/agent.py`):
  `~/.config/bix/remote-agent-read-token` opens only `GET /api/agent/state`
  (read-only Shield query, no wake/IR); `~/.config/bix/remote-agent-act-token`
  opens only `POST /api/agent/scene/tv|game` (never `off`). Both 600, mounted
  :ro, read per request (rotate by rewriting the file); missing or empty file
  refuses the route. Requests with Cloudflare headers are refused, so these
  work only from the host on 127.0.0.1:3016. Neither token opens a JWT route.
- Own `remote` network (172.30.16.0/24); serial passthrough via `devices:` +
  `group_add` dialout in compose.

## Gotchas

- One process owns the serial port (the service opens it exclusively). Stop
  `remote` before flashing or using any other serial tool.
- The emitter's range is a few cm: it's taped to the amp's IR window. "Sent ok"
  means the light went out, not that the amp acted; IR has no feedback.
- `On`/`Off` are discrete and safe to repeat; the remote's own Power is a toggle
  and isn't exposed.
- `tv on|off` is Shield wake/sleep only; the amp is untouched.
- `scenes.play` launches first, then runs GAME: deploy-api holds the launch
  until HDMI connects.
- HDMI connector status on the HX100G is only an "amp went off" signal, not "amp
  is on" (README, task 7).
- Every request except `/healthz` and `/api/agent/...` needs a valid Access JWT (`ACCESS_AUD` in compose), so
  `curl 127.0.0.1:3016/api/...` gets 403, including from inside the container.
  Test IR through remote.bix.computer in a logged-in browser. The Shield alone
  can be driven with `docker exec apps-remote-1 python` + `shield.Shield` (ADB
  needs no port), but a second `Modem` can't open the serial port while the
  service holds it. Never set `ACCESS_DEV_BYPASS` for a test.
- The Shield's address (192.168.0.36) is hard-coded in compose; if its DHCP
  lease changes, scenes fail with an ADB error until SHIELD_ADDR is updated.
- If the ESP is replugged, the container keeps a stale device node: healthz goes
  503 and the healthcheck unhealthy until `docker compose up -d --force-recreate remote`.
