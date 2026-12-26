"""Restrict the origin before Flask opens a session. No trust in forwarded headers."""
import re
from flask import request
from flask.sessions import SecureCookieSessionInterface
from werkzeug.wrappers import Response

LOCAL = "127.0.0.1:8050"
MAX_REQUEST = 96 * 1024**2  # Dash may send multiple validated data vectors at once


class Origins:
    def __init__(self, app, config):
        self.app = app
        self.config = config

    def __call__(self, env, start):
        host = env.get("HTTP_HOST", "").lower()
        remote = self.config.get("PRIVATE_HOST")
        if env.get("REMOTE_ADDR") != "127.0.0.1" or not (host == LOCAL or (
                remote and host == remote and re.fullmatch(r"[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net", host))):
            return Response("Invalid origin", status=400)(env, start)
        for key in list(env):
            if key.startswith(("HTTP_X_FORWARDED", "HTTP_FORWARDED")):
                del env[key]
        env["wsgi.url_scheme"] = "http" if host == LOCAL else "https"
        return self.app(env, start)


class Cookies(SecureCookieSessionInterface):
    def get_cookie_secure(self, app):
        return request.is_secure

    def get_cookie_name(self, app):
        return "__Host-solar" if request.is_secure else "solar_local"


def headers(response):
    h = response.headers
    h["Cache-Control"] = "no-store, private"
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "same-origin"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.is_secure:
        h["Strict-Transport-Security"] = "max-age=31536000"
    # Dash emits inline scripts and AG Grid evaluates formatters. Keep login stricter.
    scripts = "'self'" if request.path == "/login" else "'self' 'unsafe-inline' 'unsafe-eval'"
    h["Content-Security-Policy"] = (
        f"default-src 'self'; script-src {scripts}; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
        "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; "
        "object-src 'none'; form-action 'self'")
    return response
