"""Exercise process and Serve guards without touching a host listener."""
from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest

pytest.importorskip("fcntl", reason="The optional Serve controller uses POSIX process locks")

from scripts import control


@pytest.fixture
def manager(monkeypatch):
    mock = Mock()
    mock.private_host.return_value = "lab.example.ts.net"
    mock.mapping.return_value = "empty"
    mock.listener.return_value = None
    for field in ("mapping", "private_host", "change", "verify_listener"):
        monkeypatch.setattr(control.tailnet, field, getattr(mock, field))
    for field in ("listener", "spawn", "stop_process", "wait_ready"):
        monkeypatch.setattr(control, field, getattr(mock, field))
    return mock


def test_start_then_repeat(manager):
    manager.mapping.side_effect = ["empty", "ours", "ours", "ours"]
    manager.listener.side_effect = [None, 42, 42, 42]
    manager.spawn.return_value.pid = 42
    control.control("start")
    control.control("start")
    manager.spawn.assert_called_once()
    manager.change.assert_called_once_with("enable")
    manager.wait_ready.assert_called_once_with(manager.spawn.return_value)
    assert manager.verify_listener.call_count == 2


def test_stop_proxy_first_and_repeat(manager):
    manager.mapping.side_effect = ["ours", "empty", "empty", "empty"]
    manager.listener.side_effect = [42, None]
    control.control("stop")
    control.control("stop")
    manager.change.assert_called_once_with("disable")
    manager.stop_process.assert_called_once_with(42)
    actions = [c[0] for c in manager.mock_calls]
    assert actions.index("change") < actions.index("stop_process")


@pytest.mark.parametrize("action", ["stop", "start"])
def test_other_serve_config_untouched(manager, action):
    manager.mapping.return_value = "other"
    with pytest.raises(SystemExit):
        control.control(action)
    manager.change.assert_not_called()
    manager.spawn.assert_not_called()
    manager.stop_process.assert_not_called()


def test_failed_disable_keeps_listener(manager):
    manager.listener.return_value = 42
    manager.mapping.return_value = "ours"
    with pytest.raises(SystemExit):
        control.control("stop")
    manager.stop_process.assert_not_called()


@pytest.mark.parametrize("after", ["empty", "ours"])
def test_failure_only_rolls_back_when_safe(manager, after):
    manager.mapping.side_effect = ["empty", after]
    child = manager.spawn.return_value
    child.poll.return_value = None
    manager.change.side_effect = SystemExit("failure")
    with pytest.raises(SystemExit):
        control.control("start")
    assert child.terminate.called == (after == "empty")


def test_orphan_proxy_requires_explicit_cleanup(manager):
    manager.mapping.return_value = "ours"
    with pytest.raises(SystemExit):
        control.control("start")
    manager.spawn.assert_not_called()
    manager.mapping.side_effect = ["ours", "empty"]
    control.control("stop")
    manager.change.assert_called_once_with("disable")
    manager.stop_process.assert_not_called()


def test_refuse_changed_pid(monkeypatch):
    kill = Mock()
    monkeypatch.setattr(control.os, "kill", kill)
    monkeypatch.setattr(control, "listener", lambda: 101)
    with pytest.raises(SystemExit):
        control.stop_process(100)
    kill.assert_not_called()


@pytest.mark.parametrize("host,command,folder,ok", [
    ("127.0.0.1", "python app.py --tailscale", control.ROOT, True),
    ("127.0.0.1", "python app.py --tailscale", "/other", False),
    ("127.0.0.1", "python app.py", control.ROOT, False),
    ("127.0.0.1", "python unrelated.py", control.ROOT, False),
    ("*", "python app.py --tailscale", control.ROOT, False),
])
def test_identify_listener(monkeypatch, host, command, folder, ok):
    output = [f"p42\nf8\nn{host}:8050\n", command, f"p42\nfcwd\nn{folder}\n"]
    monkeypatch.setattr(control.subprocess, "run", Mock(side_effect=[
        CompletedProcess([], 0, stdout=s, stderr="") for s in output]))
    if ok:
        assert control.listener() == 42
    else:
        with pytest.raises(SystemExit):
            control.listener()
