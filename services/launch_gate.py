"""Temporarily reserve the social network for staff until the public launch."""
from datetime import datetime, timezone
from pathlib import Path

import config

from starlette.requests import Request
from starlette.responses import HTMLResponse, Response

# 12 December 2026, 00:00 in Novosibirsk (MSK+4).
OPEN_AT = datetime(2026, 12, 11, 17, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parent.parent


def before_launch():
    return config.env_bool("LAUNCH_GATE_ENABLED", True) and datetime.now(timezone.utc) < OPEN_AT


class LaunchGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not before_launch():
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        public = path in ("/login", "/logout", "/healthz") or path.startswith(
            ("/static/css/", "/static/fonts/", "/static/brand/", "/static/js/", "/i18n/")
        )
        if scope["type"] == "http" and public:
            await self.app(scope, receive, send)
            return
        from database import SessionLocal
        from auth import get_current_user

        with SessionLocal() as db:
            user = get_current_user(Request({**scope, "type": "http"}), db)
            staff = bool(user and (user.is_owner or user.is_moderator))
        if staff:
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["method"] not in ("GET", "HEAD"):
            response = Response(status_code=503, headers={"Cache-Control": "no-store"})
        else:
            from jinja2 import Environment, FileSystemLoader
            env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
            response = HTMLResponse(
                env.get_template("launch_wait.html").render(),
                headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
            )
        await response(scope, receive, send)
