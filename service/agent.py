"""Token auth for the host-only agent routes (/api/agent/...).

Two tokens, each in its own file mounted read-only (like the launch token):
the read token opens GET /api/agent/state, the act token opens POST
/api/agent/scene/{tv|game}. Neither opens any other route, and the Access JWT
routes never look at them. Files are read per request, so rotating one needs
no restart; a missing or empty file refuses its route (fail closed).

These routes are for processes on the host (127.0.0.1:3016), never the
tunnel: a request carrying Cloudflare's headers is refused even with a
valid token.
"""
import hmac
import logging

from fastapi import HTTPException, Request

import config

log = logging.getLogger("remote.agent")

HEADER = "x-agent-token"
# cloudflared adds Cf-Connecting-IP to every tunnel request, and Access adds
# its JWT; host callers send neither.
CLOUDFLARE_HEADERS = ("cf-connecting-ip", "cf-access-jwt-assertion")

# The scenes an agent may fire. Never "off": that's Matt's call.
AGENT_SCENES = ("tv", "game")


def _expected(path: str) -> bytes | None:
    """The token in `path`, or None when it's missing, unreadable or empty."""
    try:
        with open(path, "rb") as f:
            token = f.read().strip()
    except OSError as e:
        log.warning("agent token file unreadable (%s): agent route off", type(e).__name__)
        return None
    if not token:
        log.warning("agent token file is empty: agent route off")
        return None
    return token


def _check(request: Request, route: str, token_path: str) -> None:
    """Raise 403 unless the request comes from the host with the token in
    `token_path`. Logs the refusal (never the token)."""
    if any(h in request.headers for h in CLOUDFLARE_HEADERS):
        log.warning("agent %s refused: request came through Cloudflare", route)
        raise HTTPException(status_code=403, detail="agent routes are host-only")
    expected = _expected(token_path)
    if expected is None:
        raise HTTPException(status_code=403, detail="agent access is off")
    given = request.headers.get(HEADER, "").strip().encode()
    if not given or not hmac.compare_digest(given, expected):
        log.warning("agent %s refused: %s token", route, "wrong" if given else "no")
        raise HTTPException(status_code=403, detail="forbidden")


def require_read(request: Request) -> None:
    _check(request, "state", config.AGENT_READ_TOKEN)


def require_act(request: Request) -> None:
    _check(request, "scene", config.AGENT_ACT_TOKEN)
