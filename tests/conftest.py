"""Functional Dash tests sign into an isolated administrator account via the real login."""
import re
import secrets
import pytest

from auth.models import set_password


def login(client, name, password, base="http://127.0.0.1:8050", next_path="/"):
    form = client.get("/login", base_url=base)
    token = re.search(rb'name="csrf_token" value="([^"]+)"', form.data)[1].decode()
    return client.post("/login", base_url=base, headers={"Referer": base+"/login"},
                       query_string={"next": next_path},
                       data={"csrf_token": token, "username": name, "password": password})


def csrf(client, base="http://127.0.0.1:8050"):
    page = client.get("/", base_url=base)
    assert page.status_code == 200
    return re.search(rb'name="csrf-token" content="([^"]+)"', page.data)[1].decode()


@pytest.fixture(scope="session")
def signed_browser(tmp_path_factory):
    from app import server
    root = tmp_path_factory.mktemp("dash") / "auth"
    password = secrets.token_urlsafe(32)
    set_password(root, "fixture", password, create=True)
    server.config["ACCOUNT_HOME"] = root
    server.config["SERVER_NAME"] = "127.0.0.1:8050"
    client = server.test_client()
    assert login(client, "fixture", password).status_code == 303
    client.environ_base["HTTP_HOST"] = "127.0.0.1:8050"
    client.environ_base["HTTP_X_CSRFTOKEN"] = csrf(client)
    return client


@pytest.fixture
def authenticated_callbacks(signed_browser, monkeypatch):
    """Existing callback helpers request a client internally."""
    from app import server
    monkeypatch.setattr(server, "test_client", lambda: signed_browser)
