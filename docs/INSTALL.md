[SolarLab](../README.md) / Installation

# Install, configure and run SolarLab

**Choose a host first.** One computer runs Python and stores the administrator database. Other devices only need an approved Tailscale connection and a browser. They do not need Conda, a Git clone or another administrator. If the Mac already hosts SolarLab, skip installation and go to [daily commands](#daily-commands).

| Platform | Access an existing host | Run the Python server |
| --- | --- | --- |
| macOS | Safari or Chrome over private HTTPS | Tested on Apple silicon with Python 3.12.16 |
| Linux | Browser over private HTTPS | POSIX instructions below. No Linux runtime verification in this release |
| Windows | Browser over private HTTPS | Use a Linux environment in WSL 2 for local development. Native Windows hosting is unsupported |
| iPhone or iPad | Tailscale and Safari | Use the desktop host |

## macOS

Use Terminal. Check `git --version`, `conda --version` and `command -v lsof`. Install [Git](https://git-scm.com/downloads) and [Conda](https://docs.conda.io/projects/conda/en/stable/user-guide/install/index.html) if missing. For remote use, connect the Mac to Tailscale and confirm the CLI works with `tailscale status`. Continue to [checkout and setup](#checkout-and-setup).

For the existing Mac checkout, a single line works from any Terminal directory.

```bash
~/Documents/residential-energy-platform/solarlab start
```

Use the same path with `status` or `stop`. No second Terminal is needed.

## Linux

Use a normal user account with a private home directory. Check for Bash, Git, Conda, `ps` and `lsof`. If one is absent use your distribution's approved installation process. On Ubuntu the utilities are in `bash`, `git`, `procps` and `lsof`. For private hosting, follow [Tailscale's Linux instructions](https://tailscale.com/download/linux) and verify the account can inspect and manage Serve. Do not run SolarLab as root.

Use a native Linux filesystem for the project and home directory. Follow [checkout and setup](#checkout-and-setup). SolarLab currently uses the same home-relative `Library/Application Support/SolarLab` account directory as on macOS. Keep the account directory private. If your platform has different process or port reporting, the launcher may refuse to operate. Use local-only mode to diagnose it.

## Windows

**Using the Mac as host** is the simplest route. Connect [Tailscale for Windows](https://tailscale.com/download/windows) to the same tailnet and approve the device. Open the private HTTPS URL from the Mac's `./solarlab status` in Edge, Chrome or Firefox. Use the same SolarLab credentials. A Windows browser has its own scenario library.

**Local development** uses [Windows Subsystem for Linux](https://learn.microsoft.com/en-us/windows/wsl/install) because file ownership, locking, process detection and signal handling rely on POSIX. In PowerShell, inspect installed distributions.

```powershell
wsl --list --verbose
```

If WSL is missing, review Microsoft's installation instructions first. Installing a distribution is a separate administrative action. For an existing Ubuntu distribution run `wsl -d Ubuntu`. Inside Ubuntu, use Linux Git and Conda, keep the project under your Linux home directory, and follow the setup below. Use `python app.py` for local development. Try [127.0.0.1:8050](http://127.0.0.1:8050/) from Windows using [WSL localhost forwarding](https://learn.microsoft.com/en-us/windows/dev-environment/wsl-interop). If loopback or the host check fails, use the existing Mac host. Do not widen the bind address or set a port proxy. This guide does not assume private Serve works across separate WSL and Windows network stacks.

## Checkout and setup

Use a terminal on the **host** with access to this private repository. Existing users can skip cloning and enter their checkout. Use your Git credential manager. Keep access tokens out of clone URLs.

```bash
git clone https://github.com/rs-pillai/residential-energy-platform.git
cd residential-energy-platform
conda env list
```

Only on a new host where the named environment is missing, initialise it once.

```bash
conda create --name residential_solar_platform python=3.12 pip
```

On an existing host reuse the environment. Install the pinned versions and check imports and dependencies.

```bash
conda activate residential_solar_platform
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -v
```

The pins were tested on macOS. Wheel availability depends on the target platform and Python version. Record and test any changes before comparing scientific results.

Create the single administrator once from an interactive terminal. Use a unique password of 15–1024 characters. Entry is hidden. No registration service is exposed.

```bash
python scripts/create_user.py
```

Use `python scripts/reset_password.py` for recovery. It preserves the account ID and invalidates existing sessions. [Account and storage details](AUTHENTICATION.md)

## Daily commands

### Local only

With Serve off, activate the environment and run `python app.py`. Visit [the local login](http://127.0.0.1:8050/). Use **Control-C** to stop this foreground process. Close it before switching to private mode. The private launcher deliberately refuses to take over a local-only process.

### Private phone or desktop access

Follow [first-time network setup](TAILSCALE_SETUP.md#first-time) before the first launch. The wrapper uses the named Conda environment, starts a detached background server and manages this one Serve mapping. Run whichever single command you need from the project root.

| Command | Behaviour |
| --- | --- |
| `./solarlab start` | Checks existing services, starts the loopback app, verifies login protection, enables private HTTPS and prints the URL. A repeated start reuses the matching instance. |
| `./solarlab status` | Shows the verified local listener and the actual tailnet URL, or reports that hosting is off. |
| `./solarlab stop` | Removes only this project's exact Serve mapping, confirms it is gone, then signals the identified application. Repeating stop is safe. |

On the phone, enable Tailscale, open the printed **HTTPS** address and sign in. Keep the host awake and connected. Once startup completes, the Terminal can close. The commands do not install a startup service, quit the Tailscale client, change ACLs or enable Funnel. Save active studies before stopping. Restarting signs everyone out.

## Configuration

| Setting | Where | Meaning |
| --- | --- | --- |
| Bind address | [config.py](../config.py) | Fixed at `127.0.0.1:8050`. The host check and Serve target depend on this value. |
| HTTPS hostname | Tailscale CLI | Taken from this node's active DNS name. No personal hostname is stored in Git. |
| Login lifetime | `SOLARLAB_SESSION_HOURS` | 12 hours by default, whole hours 1–168. Idle expiry is 30 minutes. |
| Administrator | Terminal scripts | Local SQLite database under the host user's home directory. Use the same OS account on each launch. |
| Site and system | Solar Resource and Battery Storage | Latitude, longitude, irradiance source, AC export limit, PV conversion assumptions, storage bounds and power. |
| Tariff | Electricity Tariffs | GBP, EUR or USD. Enter minor units per kWh or day. Choose UTC or Europe/London and up to three overrides. |
| Investment | Costs and Finance | Major currency units, price year, 1–50 years, real discount and energy price growth, decline and renewal cycles. |
| Study preferences | Optimisation and Saved Scenarios | Supply prices and project constraints. Save named variants before applying a design. |

Example for an eight-hour maximum session on a **fresh** private launch:

```bash
SOLARLAB_SESSION_HOURS=8 ./solarlab start
```

A second start reuses the same process and does not change its environment. Use the [user guide](USER_GUIDE.md) for input schemas and [methods](METHODS.md) for calculation details.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Conda unavailable | Open a Conda-initialised shell and activate the named environment. The launcher also recognises the standard Mac Anaconda installation. |
| Permission denied on the launcher | From the repository root use `bash ./solarlab status`. A Git checkout normally preserves its executable flag. |
| Address 8050 in use | Inspect `lsof -nP -iTCP:8050 -sTCP:LISTEN`. Stop a previous foreground session from its own Terminal. Never terminate an unidentified process. |
| Different Serve or Funnel configuration | Inspect `tailscale serve status --json` and `tailscale funnel status`. Do not overwrite port 443 or reset other services. |
| Serve active but app stopped | Run `./solarlab stop` to remove a matching stale mapping, then start again. Never leave 8050 available to another app behind an active proxy. |
| Tailscale unavailable | Restore the connection and verify `tailscale status`. The launcher refuses to release the app port if it cannot verify that Serve is off. |
| App fails at startup | With Serve off and the port free, activate Conda and run `python app.py --tailscale` in the foreground for diagnostics. Stop it with Control-C before retrying the launcher. |
| Blank or missing projects | Check the original protocol, hostname, port and browser profile. Restore a private JSON backup on a new device. |
