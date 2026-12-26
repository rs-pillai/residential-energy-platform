# SolarLab security and verification record

## Boundaries

SolarLab is a personal, single-administrator application. A remote request
must pass both the tailnet's device policy and the web application login.
Other local processes on the computer may contact loopback, so the application
also requires a login locally. See [network operations](TAILSCALE_SETUP.md)
and [account operations](AUTHENTICATION.md).

Before this change, the launch block in app.py overrode the loopback setting,
and a Python development server was listening on every IPv4 interface on 8050.
There was no authentication gate. The original process was identified by
command and project directory and stopped. Tailscale was running with one
iOS peer and no Serve or Funnel configuration. The application firewall was
already disabled. Firewall settings were left untouched.

### Local desktop launch

The [desktop launchers](INSTALL.md) use only the local address and never invoke the Serve controller. A local browser reaches Waitress directly at step 2 below. [Account folder safeguards](AUTHENTICATION.md) use ownership and mode bits on Mac and Linux, and Windows access control lists on Windows. The previous network verification record concerns the optional Mac workflow.

### Request path

1. A personal Tailscale device connects to private HTTPS port 443. Serve
   terminates TLS on the Mac. Its only configured target is the loopback
   HTTP service. There is no file serving, tunnel to a public hostname or
   sharing of another local service.
2. Waitress serves the existing Flask and Dash application on the fixed
   loopback port in one process with four threads and debug off. It limits
   request bodies to 96 MiB to accommodate Dash callback requests containing
   several base64 inputs and expanded interval series. Large requests can
   consume memory and transient OS-managed buffers or temporary files.
3. The WSGI wrapper in `auth/security.py` accepts only loopback peers.
   The Host header must match the exact local host and port or, in private
   mode, the node's current DNS name. The latter selects HTTPS cookie and
   CSRF semantics. No forwarded host, scheme, user or client address supplies
   authentication. No arbitrary proxy chain is trusted.
4. `auth/login.py` installs Flask-Login, Flask-Limiter and Flask-WTF before
   Dash. Only the login form, its stylesheet and script and the two
   branding images are intentionally public to reachable clients. Unknown
   APIs, Dash layouts, callbacks, settings and downloads require an active
   session. A logged-out page redirects to sign-in. Data requests receive
   a generic error. The protected bootstrap script handles expired sessions.
   Session and password handling are described in [Authentication](AUTHENTICATION.md).
5. `auth/models.py` uses parameterised SQL for user input, ownership and
   session lookups. Only the Terminal scripts can create or reset an account.
   Permissions are centralised in `auth/permissions.py`. The current browser
   library stores its owner alongside the original IndexedDB stores. A
   server-side ownership check precedes normal library actions. There is no
   server endpoint that accepts a household file path or lists local files.
6. Responses use no-store, frame denial, same-origin referrers, MIME sniffing
   prevention, restricted browser permissions and content security policy.
   Private HTTPS responses include HSTS. Login scripts are same-origin only.
   The dashboard still permits inline scripts and dynamic evaluation for
   Dash components and AG Grid formatters. Do not add untrusted HTML, scripts
   or user-defined JavaScript. Unexpected application errors return generic
   messages and log exception class only. Avoid verbose request logging,
   credentials in URLs and sharing browser captures.

## Data and limitations

- CSV input adapters enforce an 8 MiB decoded limit per file, reject path
  components, validate encoding, headers, interval order, units, range and
  completeness before publishing a series. CSV names are labels. Files
  are never opened by a supplied path. Excel files are unsupported and
  rejected. Renaming a workbook cannot make it a valid UTF-8 CSV. Scenario
  backups use a separate 32 MiB JSON limit, Pydantic validation and replay.
- No application table stores demand, weather, scenarios, model results or
  PDFs. Existing external weather requests still send chosen coordinates to
  the selected provider when requested. Use CSV for fully local modelling.
- Authentication protects requests. It does not encrypt SQLite, IndexedDB,
  downloads, temporary files or backups, erase existing data from a lost
  device, or terminate already-running calculations. Keep browser and OS
  accounts private. An authorised user can modify local scenario data.
  Imported files and downloaded results are not signed evidence.
- Restrict approved devices before relying on this network. Tailnet peers
  allowed by the current rules may reach the login even when they cannot
  log in. Review the disabled firewall separately in macOS settings. No
  firewall exception is required by the application design. No changes
  were made to the firewall, router, system startup, SSH, routes or exit
  nodes. Router configuration was not independently inspected.
- Background Serve survives an app shutdown. Disable the mapping before
  stopping the app or using 8050 for any other program. The Serve helper
  checks visible listeners and refuses unfamiliar mappings. Never use a
  global reset. If the Mac is shared with untrusted local users, keep the
  mapping off until the host is secured.

## Private launcher

Use `./solarlab start`, `./solarlab status` and `./solarlab stop` from the
repository root. The wrapper uses Conda and starts the app as the current
user without installing a system service. A per-checkout lock serialises
commands. The controller checks the listener address, Python command and
working directory, then rechecks ownership before signalling. It only
disables the exact SolarLab Serve mapping. A stopped server with a stale
mapping requires an explicit stop before restarting. If Serve cannot be
verified, keep the port occupied until the mapping can be removed safely.

The launcher was tested on macOS against the running private service.
Stop removed the mapping and closed the listener. Start restored the
loopback listener and tailnet-only HTTPS. A repeat start returned the same
PID. HTTPS login returned 200 and the unauthenticated layout returned 401.
These checks are separate from the initial authentication review below.

## Verification performed

| Check | Observed result |
| --- | --- |
| `lsof -nP -iTCP:8050 -sTCP:LISTEN` | Only 127.0.0.1:8050. No wildcard, LAN, Tailscale IP or IPv6 listener on 8050. |
| `tailscale version` and status | CLI 1.106.7, connected. |
| `tailscale serve status --json` | HTTPS 443, root handler to http://127.0.0.1:8050 only, no enabled AllowFunnel field. |
| `tailscale serve status` and `tailscale funnel status` | Both reported the same tailnet-only proxy. |
| Live GET from the Mac, loopback and HTTPS | Valid TLS on the private name. Login 200, Overview and Saved Scenarios redirect to login, layout 401 and unauthenticated Dash POST 401. Secure HTTPS cookie observed. |
| Private HTTPS login form | Empty form with valid CSRF token rejected with 401. Missing token rejected with 400. No real user credentials submitted. |
| `/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate` | Disabled before and after. No modification. |
| `python -m pytest -v` | 323 passed, none skipped. Includes the existing scientific, financial, optimisation, scenario, page and export tests. |
| `python -m pip check` | No broken requirements. |
| `python -m pip_audit --local` | One known advisory for Pillow 13.0.0, described below. |
| Browser checks with a temporary test account | Desktop and phone-width Chrome, protected deep link, password visibility, sign-in, active menu, invalid input, synthetic scenario import, save/load, optimisation, CSV/PDF download, applied design, simulation and keyboard logout. Protected layout rejected after logout. |
| Serve removal guard | Initial tests intercepted the removal command. The later launcher test above exercised live removal and restart. |

Chrome logged a Dash warning referencing the optional simulation report
snapshot before a simulation existed. The synthetic run and calculator
tests passed. This run did not exercise a physical iPhone, iPad, an external
mobile network, Safari or the real administrator login. Device approval, MFA,
effective access policy, public reachability from outside and router rules
still need the owner's review. Follow the [phone checklist](TAILSCALE_SETUP.md).
No live user account was created during testing.

## Dependencies and maintenance

Use the existing `residential_solar_platform` Conda environment.
`requirements.txt` records the installed direct versions. Re-run these
checks when updating the application.

```bash
conda activate residential_solar_platform
python -m pytest -v
python -m pip check
python -m pip_audit --local
```

The audit checks installed packages against advisories online. It reported
[Pillow CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
in ImageMath integer division and modulo. No fixed version was listed by
the audit. SolarLab has no image upload or direct ImageMath use. Keep
unsupported inputs disabled and recheck for a patched release. Test the
report generation and full suite before adopting dependency updates.
An advisory scan is not a penetration test or proof of absence of other
vulnerabilities.

For an incident, disable only the SolarLab mapping, revoke untrusted devices,
reset the administrator password, check local and identity-provider access
and review backups. Do not re-enable Serve until both access controls
are verified.
