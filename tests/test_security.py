"""Exercise the real server guard with isolated SQLite data and temporary credentials."""
import os
import secrets
import stat

import pytest
from auth import models
from auth.login import create_server
from auth.security import MAX_REQUEST
from conftest import login, csrf
from services.demand import DemandError, load_upload
from services.solar import SolarError, upload
from services.scenarios import import_file
from scripts import tailnet

LOCAL = "http://127.0.0.1:8050"
HOST = "laptop.example.ts.net"


@pytest.fixture
def site(tmp_path):
    application = create_server(lambda: {"/", "/optimisation"})
    application.config.update(ACCOUNT_HOME=tmp_path / "auth", PRIVATE_HOST=HOST,
                              SERVER_NAME="127.0.0.1:8050")
    from flask import render_template_string
    application.add_url_rule("/", "home", lambda: render_template_string(
        '<meta name="csrf-token" content="{{ csrf_token() }}">'))
    return application


@pytest.fixture
def account(site):
    password = secrets.token_urlsafe(70)
    models.set_password(site.config["ACCOUNT_HOME"], "owner", password, create=True)
    return password


def test_hash_salt_single_account_and_permissions(site, account):
    root = site.config["ACCOUNT_HOME"]
    path = root/"accounts.sqlite3"
    with models.connect(root) as db:
        encoded, = db.execute("SELECT password_hash FROM users").fetchone()
    assert encoded.startswith("$argon2id$") and models.PASSWORD.verify(encoded, account)
    assert account.encode() not in path.read_bytes()
    assert models.PASSWORD.hash(account) != encoded
    with pytest.raises(ValueError):
        models.set_password(root, "other", account, create=True)
    with pytest.raises(ValueError):
        models.set_password(root, "owner", "short", create=False)
    if os.name == "nt":
        from auth.windows import require_private
        import win32security as security
        require_private(root)
        require_private(path)
        acl = security.ACL()
        acl.AddAccessAllowedAce(security.ACL_REVISION, 1, security.ConvertStringSidToSid("S-1-1-0"))
        security.SetNamedSecurityInfo(str(path), security.SE_FILE_OBJECT,
                                      security.DACL_SECURITY_INFORMATION, None, None, acl, None)
    else:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        path.chmod(0o644)
    with pytest.raises(PermissionError), models.connect(root):
        pass


def test_no_account_no_default_or_registration(site):
    c = site.test_client()
    assert login(c, "", "").status_code == 401
    assert c.post("/register").status_code == 401
    assert not site.config["ACCOUNT_HOME"].exists()


def test_generic_errors_and_throttle(site, account):
    c = site.test_client()
    for name in ["owner", "nonexistent", "' OR 1=1", "owner", "different"]:
        response = login(c, name, secrets.token_hex(16))
        assert response.status_code == 401
        assert b"Invalid username or password." in response.data
    assert login(c, "owner", account).status_code == 429


def test_csrf_and_logout_replay(site, account):
    c = site.test_client()
    assert c.post("/login", data={"username": "owner", "password": account}).status_code == 400
    before = c.get_cookie("solar_local", domain="127.0.0.1").value
    result = login(c, "owner", account, next_path="/optimisation")
    assert result.status_code == 303 and result.location == "/optimisation"
    cookie = c.get_cookie("solar_local", domain="127.0.0.1")
    assert cookie.http_only and cookie.same_site == "Strict" and cookie.value != before
    assert c.post("/logout").status_code == 403
    assert c.post("/auth/activity").status_code == 403
    assert c.post("/logout", headers={"X-CSRFToken": csrf(c)}).status_code == 303
    c.set_cookie("solar_local", cookie.value, domain="127.0.0.1")
    assert c.get("/auth/session").status_code == 401


@pytest.mark.parametrize("expiry", ["idle", "absolute", "reset"])
def test_expiry_and_reset(site, account, expiry):
    c = site.test_client()
    assert login(c, "owner", account, next_path="//example.org").location == "/"
    root = site.config["ACCOUNT_HOME"]
    assert c.get("/auth/session").status_code == 200
    if expiry == "reset":
        new = secrets.token_urlsafe(45)
        models.set_password(root, "owner", new, create=False)
    else:
        with models.connect(root) as db:
            if expiry == "idle":
                db.execute("UPDATE sessions SET last_seen=last_seen-1800")
            else:
                db.execute("UPDATE sessions SET started=started-43200")
    assert c.get("/auth/session").status_code == 401
    if expiry == "reset":
        assert login(c, "owner", account).status_code == 401
        assert login(c, "owner", new).status_code == 303


def test_permissions_and_account_isolation(site, account):
    c = site.test_client()
    login(c, "owner", account)
    owner = c.get("/auth/session").json["owner"]
    headers = {"X-CSRFToken": csrf(c)}
    assert c.post("/auth/library", json={"owner": owner}, headers=headers).status_code == 200
    assert c.post("/auth/library", json={"owner": "another"}, headers=headers).status_code == 403
    with models.connect(site.config["ACCOUNT_HOME"]) as db:
        db.execute("UPDATE users SET role='viewer'")
    assert c.get("/auth/session").status_code == 403
    assert c.post("/auth/library", json={"owner": owner}, headers=headers).status_code == 403


def test_https_host_proxy_and_cookies(site, account):
    c = site.test_client()
    base = "https://" + HOST
    assert c.get("/", base_url="https://other.invalid").status_code == 400
    assert c.get("/", environ_overrides={"REMOTE_ADDR":"192.168.0.1"}).status_code == 400
    fake = c.get("/login", headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": HOST})
    assert "Secure" not in fake.headers["Set-Cookie"]
    response = login(c, "owner", account, base)
    assert response.status_code == 303
    cookie = c.get_cookie("__Host-solar", domain=HOST)
    assert cookie.secure and cookie.http_only and cookie.same_site == "Strict"
    assert "Strict-Transport-Security" in response.headers
    assert c.get("/auth/session", base_url=base).status_code == 200
    c.set_cookie("solar_local", cookie.value, domain="127.0.0.1")
    assert c.get("/auth/session").status_code == 401
    headers = {"X-CSRFToken":csrf(c, base), "Referer":base+"/"}
    assert c.post("/auth/activity", base_url=base, headers=headers).status_code == 200
    headers["Origin"] = "https://evil.invalid"
    assert c.post("/auth/activity", base_url=base, headers=headers).status_code == 403


def test_real_dash_gate(signed_browser):
    import dash
    from app import server
    anon = server.test_client()
    for page in dash.page_registry.values():
        response = anon.get(page["path"])
        assert response.status_code == 302 and response.location.startswith("/login?")
    for url in ("/_dash-layout", "/_dash-dependencies", "/assets/scenarios.js", "/auth/session",
                "/download/simulation.csv", "/api/results", "/assets/../app.py", "/auth-static/session.js"):
        assert anon.get(url).status_code == 401
    for key in ("opt-download.data", "library-download.data", "balance-download.data"):
        assert anon.post("/_dash-update-component", json={"output":key}).status_code == 401
    r = signed_browser.post("/_dash-update-component", json={}, headers={"X-CSRFToken":"invalid"})
    assert r.status_code == 403
    assert "no-store" in r.headers["Cache-Control"]


@pytest.mark.parametrize("name", ["../sample.csv", "dir\\sample.csv", "data.xlsx", "data.xls", "a\0.csv"])
def test_unsafe_upload_names(name):
    with pytest.raises(DemandError, match="extension"):
        load_upload("",name,"UTC",None)
    with pytest.raises(SolarError, match="weather CSV"):
        upload("",name,None)


def test_size_limits(site, account):
    c = site.test_client()
    assert c.post("/login", data=b"x"*16385, content_type="application/x-www-form-urlencoded").status_code == 413
    login(c, "owner", account)
    r = c.post("/auth/library", headers={"X-CSRFToken":csrf(c)}, content_type="application/json",
               environ_overrides={"CONTENT_LENGTH": str(MAX_REQUEST+1)})
    assert r.status_code == 413
    with pytest.raises(ValueError):
        import_file("x"*(45*1024**2))


@pytest.mark.parametrize("action", ["enable","disable"])
def test_do_not_overwrite_or_reset_another_service(monkeypatch, action):
    calls = []
    monkeypatch.setattr(tailnet, "private_host", lambda: HOST)
    monkeypatch.setattr(tailnet, "cli", lambda *args: calls.append(args) or '{"TCP":{"443":{"HTTPS":true}}}')
    with pytest.raises(SystemExit):
        tailnet.change(action)
    assert calls == [("serve","status","--json")]


def test_serve_guard_only_manages_the_exact_mapping(monkeypatch):
    import json
    from unittest.mock import Mock
    target = "http://127.0.0.1:8050"
    current = {"TCP":{"443":{"HTTPS":True}},
               "Web":{HOST+":443":{"Handlers":{"/":{"Proxy":target}}}}}
    monkeypatch.setattr(tailnet, "private_host", lambda: HOST)
    run = Mock()
    monkeypatch.setattr(tailnet.subprocess, "run", run)
    listener = Mock()
    monkeypatch.setattr(tailnet, "verify_listener", listener)
    cli = Mock(return_value="{}")
    monkeypatch.setattr(tailnet, "cli", cli)
    tailnet.change("enable")
    listener.assert_called_once_with(HOST)
    run.assert_called_once_with(["tailscale", "serve", "--bg", "--https=443", target], check=True)
    cli.reset_mock()
    cli.return_value = json.dumps(current)
    tailnet.change("disable")
    assert cli.call_args_list[1].args == ("serve", "--https=443", "off")
    cli.reset_mock()
    cli.return_value = json.dumps(current | {"AllowFunnel": {HOST+":443": True}})
    with pytest.raises(SystemExit):
        tailnet.change("disable")
    cli.assert_called_once_with("serve", "status", "--json")


def test_no_echo_or_command_line_account_setup(monkeypatch, tmp_path):
    from scripts import account
    monkeypatch.setattr(account, "HOME", tmp_path/"private")
    monkeypatch.setattr(account.sys, "argv", ["create_user.py", "not-allowed"])
    with pytest.raises(SystemExit):
        account.manage(True)
    monkeypatch.setattr(account.sys, "argv", ["create_user.py"])
    monkeypatch.setattr(account.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "fixture")
    def no_hidden_terminal(prompt):
        raise account.getpass.GetPassWarning()
    monkeypatch.setattr(account.getpass, "getpass", no_hidden_terminal)
    with pytest.raises(SystemExit):
        account.manage(True)
    assert not account.HOME.exists()
    for create in (True, False):
        temporary = secrets.token_urlsafe(40)
        monkeypatch.setattr(account.getpass, "getpass", lambda _: temporary)
        account.manage(create)
        assert models.authenticate(account.HOME, "fixture", temporary, LOCAL, 3600)


def test_path_and_account_file_protection(tmp_path):
    other = tmp_path/"other"
    other.mkdir(mode=0o700)
    root = tmp_path/"linked"
    try:
        root.symlink_to(other, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows account cannot create test symlinks")
        raise
    with pytest.raises(PermissionError):
        models.set_password(root, "admin", secrets.token_urlsafe(30), create=True)
    assert not list(other.iterdir())
