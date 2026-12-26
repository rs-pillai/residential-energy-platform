"""Control this checkout's private server and its exact Serve mapping on POSIX."""
import argparse
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from scripts import tailnet

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def exclusive():
    # Kernel releases this lock on exit. No PID file to trust or clean up.
    fd = os.open(ROOT, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another SolarLab command is in progress.") from None
        yield
    finally:
        os.close(fd)


def inspect_process(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=10)
    if result.returncode or result.stderr:
        raise SystemExit("Could not verify the running process. No signal sent.")
    return result.stdout.strip()


def listener():
    """Recognise only app.py --tailscale from this directory, including manual launches."""
    result = subprocess.run(["lsof", "-nP", "-iTCP:8050", "-sTCP:LISTEN", "-Fpn"],
                            capture_output=True, text=True, timeout=10)
    if result.returncode == 1 and not result.stdout and not result.stderr:
        return None
    lines = [line for line in result.stdout.splitlines() if not line.startswith("f")]
    if (result.returncode or result.stderr or len(lines) != 2 or lines[1] != "n127.0.0.1:8050"
            or not lines[0].startswith("p") or not lines[0][1:].isdigit()):
        raise SystemExit("Unexpected listener on 8050. Check lsof. No signal sent.")
    pid = lines[0][1:]
    command = inspect_process("ps", "-ww", "-p", pid, "-o", "command=")
    cwd = inspect_process("lsof", "-a", "-p", pid, "-d", "cwd", "-Fn").splitlines()
    allowed = {f"{exe} app.py --tailscale" for exe in ("python", "python3", sys.executable)}
    if command not in allowed or f"n{ROOT}" not in cwd:
        raise SystemExit("8050 is in use by another application or local-only launch. No signal sent.")
    return int(pid)


def spawn():
    return subprocess.Popen([sys.executable, "app.py", "--tailscale"], cwd=ROOT,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def wait_ready(child):
    for _ in range(120):
        if child.poll() is not None:
            raise SystemExit("SolarLab launch failed. Check dependencies and python app.py --tailscale.")
        if listener() == child.pid:
            return
        time.sleep(.25)
    raise SystemExit("SolarLab did not start within 30 seconds.")


def stop_process(pid):
    if listener() != pid:
        raise SystemExit("Listener changed. No signal sent.")
    os.kill(pid, signal.SIGINT)
    for _ in range(60):
        time.sleep(.2)
        if listener() is None:
            return
    raise SystemExit("Serve is off. The app is still stopping. Check ./solarlab status.")


def start(host, pid, enabled):
    if enabled and not pid:
        raise SystemExit("Serve points at an empty port. Run ./solarlab stop before restarting.")
    child = None
    try:
        if not pid:
            child = spawn()
            wait_ready(child)
            pid = child.pid
        if not enabled:
            tailnet.change("enable")
        if tailnet.mapping(host) != "ours" or listener() != pid:
            raise SystemExit("Start could not be verified.")
        tailnet.verify_listener(host, check_https_port=False)
    except (Exception, SystemExit, KeyboardInterrupt):
        # Never release the port under a live or unverifiable proxy.
        if child and child.poll() is None:
            if tailnet.mapping(host) == "empty":
                child.terminate()
                child.wait(timeout=10)
            else:
                print("Kept loopback listener. Check ./solarlab status before stopping.", file=sys.stderr)
        raise
    print(f"SolarLab running (PID {pid}). Private URL: https://{host}/")


def control(action):
    host = tailnet.private_host()
    mapping = tailnet.mapping(host)
    if mapping == "other":
        raise SystemExit("Unrecognised Serve or Funnel configuration. Review tailscale serve status --json.")
    pid = listener()
    enabled = mapping == "ours"
    if action == "status":
        print(f"SolarLab: 127.0.0.1:8050 (PID {pid})" if pid else "SolarLab: stopped")
        print(f"Private Serve: https://{host}/" if enabled else "Private Serve: off")
        if enabled and not pid:
            raise SystemExit("Stale proxy. Run ./solarlab stop to remove it.")
    elif action == "start":
        start(host, pid, enabled)
    else:
        if enabled:
            tailnet.change("disable")
        if tailnet.mapping(host) != "empty":
            raise SystemExit("Serve is not confirmed off. The app has been left running.")
        if pid:
            stop_process(pid)
        print("SolarLab stopped. Private Serve is off.")


def main():
    parser = argparse.ArgumentParser(prog="./solarlab")
    parser.add_argument("action", choices=["start", "status", "stop"])
    args = parser.parse_args()
    try:
        with exclusive():
            control(args.action)
    except (OSError, subprocess.SubprocessError, KeyError, ValueError):
        raise SystemExit("Check Tailscale connectivity, lsof and tailscale serve status --json.") from None


if __name__ == "__main__":
    main()
