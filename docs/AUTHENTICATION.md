# Local administrator and sessions

## Create the first administrator

The [local launcher](INSTALL.md) prompts for this account on first use. If you already have an account, skip creation. For manual setup open a Conda-enabled terminal inside the extracted project folder under your normal computer account. On Windows use Miniforge Prompt. Run the following commands.

```bash
conda activate residential_solar_platform
python scripts/create_user.py
```

Choose your own username using 1–64 ASCII letters, digits, periods, hyphens
or underscores. Enter a unique, randomly generated password from your password
manager or a long passphrase, 15–1024 characters. Confirm it at the second
hidden prompt. No dots or characters are displayed. Passwords are never
arguments. Do not enter one in a chat or paste it into a shell command.
The script refuses non-interactive input or echoed entry. No default
credentials, registration route or second administrator are available.

The running application can see the new account immediately. If stopped,
use `python app.py` for local-only access or run `./solarlab start` after [Tailscale setup](TAILSCALE_SETUP.md).
On the same computer use [the loopback address](http://127.0.0.1:8050/). Remote devices
use the private HTTPS hostname. After authentication SolarLab opens the
requested registered page or Overview. Select **Sign out** at the bottom of
the sidebar to end this session. Sign out before leaving a device unattended.

## Reset a forgotten password or revoke every session

```bash
conda activate residential_solar_platform
python scripts/reset_password.py
```

Supply the existing username and a new password twice. Changing it revokes
all logins atomically, preserves the account identifier and keeps ownership
of the scenario library. Reopen the login page on each device. There is
no email recovery or web-based password management. If the username is lost,
read only the username from the Mac account's local database.

```bash
sqlite3 -readonly "$HOME/Library/Application Support/SolarLab/accounts.sqlite3" "SELECT name FROM users WHERE role='admin'"
```

Protect your computer login. Anyone with control of the same computer account can
reset the app password. Use a screen lock, disk encryption and private backups.
On macOS and Linux the folder is `~/Library/Application Support/SolarLab/`. The private directory must be owned by your account with mode 700 and
`accounts.sqlite3` must be a regular single-link file with mode 600. Unsafe
permissions or symbolic links cause the application to fail closed.
Do not delete the database to reset a password. A replacement administrator
would have a new owner ID. Restore a trusted backup if the database is lost,
then reset the password. Keep private scenario JSON backups separately.

On Windows, the local folder is `%LOCALAPPDATA%\SolarLab`. Python 3.12.4 or later in the 3.12 series creates a [restricted folder](https://docs.python.org/3.12/library/os.html#os.mkdir). SolarLab uses [pywin32](https://pypi.org/project/pywin32/) to check both the folder and database owner and permissions. Only the signed-in Windows user, owner rights, system and built-in administrators are accepted. Avoid junctions, network shares, hard links and removable filesystems without Windows access controls.

## What happens when you sign in

- Flask checks the host and login before Dash handles a request. Flask-Login
  loads a principal with a stable owner ID and a separate random login ID.
  Only administrators can use the workspace. Standard and viewer roles are
  reserved and denied. The real account database is outside the project.
- Argon2id hashes use 64 MiB memory, three iterations, one lane and a fresh
  library-generated salt. See [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
  Verification runs against a dummy hash even for an unknown username.
- Flask-Limiter shares a budget of five failed attempts per minute and
  twenty per hour across this single-administrator service. Wait for the
  window to expire. The counters are in memory and restart with the process.
  A tailnet peer can temporarily exhaust this shared limit.
- The login clears pre-login session state. The browser receives a signed
  session cookie. SQLite stores a digest of its random login identifier,
  the owner, origin and timestamps. No password or household data goes into
  the cookie. A fresh secret is generated in process memory each launch.
  Restarting invalidates every previous signed session. Use one process.
- The HTTPS cookie is Secure, HttpOnly, SameSite Strict and host-only.
  The local HTTP cookie has a different name and no Secure flag.
  Login records are bound to their origin. No remember-me option exists.
- Inactivity expires a session after 30 minutes. Activity includes valid
  callback requests and periodic updates after interaction. Passive status
  checks do not renew the session. Absolute lifetime defaults to 12 hours.
  To choose 8 hours for one private launch use
  `SOLARLAB_SESSION_HOURS=8 python app.py --tailscale` (1–168 whole hours).
  The server checks every request. Open tabs check approximately every
  20 seconds and on return to the foreground. Suspended browsers may delay
  the visual lock. In-flight computations may complete. Save work before
  leaving a device or restarting.
- [Flask-WTF](https://flask-wtf.readthedocs.io/en/latest/config/) checks
  state-changing requests against a session-specific form token. Dash sends
  it via a same-origin header. Login and logout use form tokens. A stale
  token, blocked cookies or a changed session can require a fresh sign-in.
  Use the exact bookmarked host and allow JavaScript and first-party cookies.

## Browser data boundaries

A personal browser profile is part of the trust boundary. Tab memory holds
active uploads, settings, charts and calculations. IndexedDB holds only
explicitly saved scenarios. Before browser library operations, SolarLab
checks the signed-in owner against the library owner via a protected endpoint.
The first administrator to open a legacy library on that origin adopts it.
Close older tabs before upgrading. Back up any important scenarios first.

The Mac loopback URL, previous LAN IP, localhost and private HTTPS are distinct
browser origins. Existing libraries do not move between them. Use an existing
private JSON backup to transfer a scenario. If a library is stranded at the
old origin, preserve the original profile and use local browser storage tools
to recover its data. Do not reopen a LAN listener. Clearing browser data can
permanently delete that library.

Browser storage is unencrypted application data. The app cannot prevent
someone with local browser/profile access from inspecting it or reading
previous downloads. Never share profiles. Before adding accounts, implement
separate per-user storage with server-enforced ownership for each object.
