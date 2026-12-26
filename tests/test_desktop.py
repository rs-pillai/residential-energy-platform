"""Desktop setup checks with isolated accounts, no live server or package installs."""
import json
import secrets
import sys
from unittest.mock import Mock

import pytest

from auth import models
from auth.windows import permitted
from scripts import account
import start_local as desktop


@pytest.mark.parametrize("existing", [True, False])
def test_select_named_environment(tmp_path, monkeypatch, existing):
    conda = tmp_path / "conda"
    conda.touch()
    monkeypatch.setenv("CONDA_EXE", str(conda))
    monkeypatch.delenv("SOLARLAB_ENTERING_ENV", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    envs = [str(tmp_path / desktop.ENV)] if existing else []
    monkeypatch.setattr(desktop.subprocess, "check_output", lambda cmd: json.dumps({"envs": envs}))
    run = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(desktop.subprocess, "run", run)
    with pytest.raises(SystemExit) as exit_info:
        desktop.enter_environment()
    assert exit_info.value.code == 0
    commands = [call.args[0] for call in run.call_args_list]
    assert [cmd[1] for cmd in commands] == (["run"] if existing else ["create", "run"])
    assert all(desktop.ENV in cmd for cmd in commands)
    assert "--no-capture-output" in commands[-1]


def test_reuse_active_environment(tmp_path, monkeypatch):
    prefix = tmp_path / desktop.ENV
    (prefix / "conda-meta").mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(prefix))
    desktop.enter_environment()


def test_install_only_needed_packages(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, "ROOT", tmp_path)
    run = Mock()
    monkeypatch.setattr(desktop.subprocess, "run", run)
    requirements = tmp_path / "requirements.txt"
    requirements.write_text('pip>=1\nmissing==1; sys_platform == "other"\n')
    desktop.prepare_packages()
    run.assert_not_called()
    requirements.write_text("solarlab-example-missing==1\n")
    monkeypatch.setattr("builtins.input", lambda _: "n")
    with pytest.raises(SystemExit, match="cancelled"):
        desktop.prepare_packages()
    run.assert_not_called()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    desktop.prepare_packages()
    assert [call.args[0][3] for call in run.call_args_list] == ["install", "check"]


def test_first_account_only(tmp_path, monkeypatch):
    root = tmp_path / "test"
    monkeypatch.setattr(models, "HOME", root)
    prompt = Mock(side_effect=lambda create: models.set_password(
        root, "fixture", secrets.token_urlsafe(32), create=create))
    monkeypatch.setattr(account, "manage", prompt)
    desktop.ensure_account()
    desktop.ensure_account()
    prompt.assert_called_once_with(create=True)


def test_local_start_binds_before_browser(monkeypatch):
    import app
    import webbrowser

    events = Mock()
    monkeypatch.setattr(app, "create_listener", events.bind)
    monkeypatch.setattr(webbrowser, "open", events.browse)
    app.start(open_browser=True)
    args = events.bind.call_args.kwargs
    assert (args["host"], args["port"]) == ("127.0.0.1", 8050)
    assert not args["expose_tracebacks"]
    events.browse.assert_called_once_with("http://127.0.0.1:8050/")
    assert [item[0] for item in events.mock_calls] == ["bind", "browse", "bind().run", "bind().close"]
    events.reset_mock()
    events.bind.side_effect = OSError("Busy")
    with pytest.raises(OSError):
        app.start(open_browser=True)
    events.browse.assert_not_called()


def test_windows_rejects_unknown_accounts_or_empty_permissions():
    private = ["S-1-5-18", "S-1-5-32-544", "S-1-3-4", "owner"]
    assert permitted("owner", "owner", private)
    assert not permitted("other", "owner", private)
    assert not permitted("owner", "owner", [])
    assert not permitted("owner", "owner", private + ["S-1-1-0"])
