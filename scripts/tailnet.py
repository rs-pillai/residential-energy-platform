"""Read only this node's status. Only explicit enable/disable actions edit Serve."""
from http.client import HTTPConnection
import json
import re
import subprocess
import sys


def cli(*args):
    return subprocess.check_output(["tailscale", *args], text=True, timeout=15)


def private_host():
    status = json.loads(cli("status", "--json"))
    name = status["Self"]["DNSName"].rstrip(".").lower()
    if status["BackendState"] != "Running" or not re.fullmatch(r"[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net", name):
        raise SystemExit("Connect this Mac to Tailscale first.")
    return name


def verify_listener(host, *, check_https_port=True):
    # Refuse to publish a different application or an insecure binding.
    def listeners(port):
        result = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fn"],
                                capture_output=True, text=True, timeout=10)
        if result.returncode not in (0, 1) or result.stderr:
            raise SystemExit("Could not verify listening ports.")
        return [line[1:] for line in result.stdout.splitlines() if line.startswith("n")]

    if (check_https_port and listeners(443)) or listeners(8050) != ["127.0.0.1:8050"]:
        raise SystemExit("Check 443 and the loopback listener on 8050. No changes.")
    conn = HTTPConnection("127.0.0.1", 8050, timeout=5)
    try:
        conn.request("GET", "/login", headers={"Host": host})
        page = conn.getresponse()
        if (page.status != 200 or "__Host-solar=" not in page.getheader("Set-Cookie", "")
                or b"SolarLab" not in page.read()):
            raise SystemExit("Start python app.py --tailscale first. No changes.")
        conn.request("GET", "/_dash-layout", headers={"Host": host})
        if conn.getresponse().status != 401:
            raise SystemExit("Protected layout check failed. No changes.")
    finally:
        conn.close()


TARGET = "http://127.0.0.1:8050"


def mapping(host):
    expected = {"TCP": {"443": {"HTTPS": True}},
                "Web": {host + ":443": {"Handlers": {"/": {"Proxy": TARGET}}}}}
    config = json.loads(cli("serve", "status", "--json"))
    if config == {}:
        return "empty"
    return "ours" if config == expected else "other"


def change(action):
    host = private_host()
    state = mapping(host)
    if action == "enable" and state == "empty":
        # Never reset other services, replace a listener or opt in to Funnel.
        verify_listener(host)
        if mapping(host) != "empty":
            raise SystemExit("Serve configuration changed. No changes.")
        subprocess.run(["tailscale", "serve", "--bg", "--https=443", TARGET], check=True)
    elif action == "disable" and state == "ours":
        print(cli("serve", "--https=443", "off"))
    else:
        raise SystemExit("Configuration not as expected. No changes. Review tailscale serve status --json.")
    print(cli("serve", "status"))
    print(cli("funnel", "status"))


if __name__ == "__main__":
    if sys.argv[1:] not in (["enable"], ["disable"]):
        raise SystemExit("Usage: python scripts/tailnet.py enable|disable")
    try:
        change(sys.argv[1])
    except (subprocess.SubprocessError, OSError, KeyError, ValueError):
        raise SystemExit("Check Tailscale connectivity and tailscale serve status --json.") from None
