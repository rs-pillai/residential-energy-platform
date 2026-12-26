"""The gate is installed before Dash registers any callbacks or routes."""
import os
import secrets

from flask import Flask, abort, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_login import LoginManager, current_user, login_user, logout_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException

from auth import models
from auth.permissions import allows
from auth.security import Cookies, MAX_REQUEST, Origins, headers

PUBLIC = {"/login", "/assets/solar.svg", "/assets/house.svg",
          "/auth-static/login.css", "/auth-static/login.js"}


def create_server(paths):
    server = Flask(__name__, static_url_path="/auth-static")
    hours = int(os.environ.get("SOLARLAB_SESSION_HOURS", "12"))
    if not 1 <= hours <= 168:
        raise ValueError("SOLARLAB_SESSION_HOURS must be 1 to 168.")
    cfg = server.config
    cfg.update(SECRET_KEY=secrets.token_bytes(32), ACCOUNT_HOME=models.HOME,
               IDLE_SECONDS=1800, SESSION_SECONDS=hours*3600, PRIVATE_HOST=None,
               SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
               SESSION_COOKIE_SECURE=True, SESSION_REFRESH_EACH_REQUEST=False,
               WTF_CSRF_TIME_LIMIT=hours*3600, MAX_CONTENT_LENGTH=MAX_REQUEST,
               MAX_FORM_MEMORY_SIZE=16384, MAX_FORM_PARTS=8, DEBUG=False)
    server.wsgi_app = Origins(server.wsgi_app, cfg)
    server.session_interface = Cookies()
    server.after_request(headers)
    manager = LoginManager(server)
    csrf = CSRFProtect()
    # All Serve requests arrive via loopback. A shared budget protects the single
    # account even if someone changes the submitted username or proxy headers.
    limiter = Limiter(key_func=lambda: "administrator", storage_uri="memory://")

    @manager.user_loader
    def load(token):
        return models.lookup(cfg["ACCOUNT_HOME"], token, request.host_url,
                             cfg["IDLE_SECONDS"], cfg["SESSION_SECONDS"])

    def destination():
        path = request.args.get("next")
        return path if path in paths() else "/"

    @server.before_request
    def gate():
        if request.path == "/login":
            request.max_content_length = 16384
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and origin != request.host_url.rstrip("/"):
                abort(403)
        if request.path in PUBLIC:
            return
        if not current_user.is_authenticated:
            if request.method == "GET" and request.path in paths():
                return redirect(url_for("login", next=request.path))
            return {"error": "Sign in required"}, 401
        if not allows(current_user):
            abort(403)

    limiter.init_app(server)
    csrf.init_app(server)

    @server.before_request
    def activity():
        # Run only after CSRF validation. Passive polling never extends a login.
        if request.method == "POST" and request.path not in ("/login", "/logout"):
            if not models.lookup(cfg["ACCOUNT_HOME"], current_user.id, request.host_url,
                                 cfg["IDLE_SECONDS"], cfg["SESSION_SECONDS"], touch=True):
                abort(401)

    @server.route("/login", methods=["GET", "POST"])
    @limiter.limit("5 per minute; 20 per hour", methods=["POST"],
                   deduct_when=lambda response: response.status_code == 401)
    def login():
        if current_user.is_authenticated:
            return redirect(destination(), 303)
        if request.method == "POST":
            name, password = request.form.get("username", ""), request.form.get("password", "")
            if len(name) <= 64 and len(password) <= 1024:
                principal = models.authenticate(cfg["ACCOUNT_HOME"], name, password, request.host_url,
                                                cfg["SESSION_SECONDS"])
                if principal:
                    session.clear()
                    session["page_id"] = secrets.token_hex(16)
                    login_user(principal, fresh=True, remember=False)
                    return redirect(destination(), 303)
            return render_template("login.html", error="Invalid username or password."), 401
        return render_template("login.html")

    @server.post("/logout")
    def logout():
        models.revoke(cfg["ACCOUNT_HOME"], current_user.id)
        logout_user()
        session.clear()
        return redirect("/login", 303)

    @server.get("/auth/session")
    @server.post("/auth/activity")
    def status():
        return {"name": current_user.name, "page": session["page_id"], "owner": current_user.owner}

    @server.post("/auth/library")
    def library():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("owner"), str):
            abort(400)
        if not allows(current_user, data["owner"]):
            abort(403)
        return {"owner": current_user.owner}

    @server.errorhandler(Exception)
    def failure(error):
        code = error.code if isinstance(error, HTTPException) else 500
        if request.path == "/login" and code in (400, 413, 429):
            message = ("Too many attempts. Please try again later." if code == 429 else
                       "Please reload the sign-in page and try again.")
            return render_template("login.html", error=message), code
        # No exception details, upload contents, request URLs or tokens in logs.
        if code >= 500:
            server.logger.error("SolarLab request failed (%s)", type(error).__name__)
        if isinstance(error, CSRFError):
            code = 403
        return {"error": "Request rejected"}, code

    return server
