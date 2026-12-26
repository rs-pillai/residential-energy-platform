[SolarLab](../README.md) / [Handbook](README.md) / Installation

# Set up SolarLab on your computer

SolarLab runs on your computer and opens in your normal web browser. **Choose your computer below.** You can run a complete study without Git, a code editor, a phone or a networking account.

[Windows](#windows) · [Mac](#macos) · [Linux](#linux) · [First sign-in](#first-sign-in) · [Start and stop](#daily-commands) · [Help](#troubleshooting)

> [!TIP]
> **Already using SolarLab?** Keep your current installation and account. Go straight to [daily commands](#daily-commands). If you are switching from an active phone session, use the [private stop command](#optional-access-from-another-device) first.

## Before you begin

You need a normal computer account, a current browser such as Edge, Firefox, Safari or Chrome, and internet access for the first installation. The steps below use **Miniforge**, a free installer that supplies Conda. Conda keeps the Python packages SolarLab needs together. You can skip Miniforge if you already have Miniforge, Miniconda or Anaconda.

**Download SolarLab once.** If the owner already gave you the ZIP file, you can skip GitHub.

1. Sign in to GitHub and open the [SolarLab repository](https://github.com/rs-pillai/residential-energy-platform). A **404** usually means you need an invitation to this private project. Accept it using the invited account, or ask the owner for a trusted ZIP.
2. Choose the green **Code** button, then **Download ZIP**. You can also [download the project ZIP directly](https://github.com/rs-pillai/residential-energy-platform/archive/refs/heads/master.zip) when signed in.
3. Follow your computer's section below. Extract the **whole folder**. The right folder contains `app.py`, `requirements.txt`, `Start-SolarLab.cmd`, `Start-SolarLab.command` and a folder called `docs`. Keep these files together.

## Windows

For a 64-bit Windows 10 or 11 PC with an Intel or AMD processor. You can run the local app directly in Windows.

1. **Install Miniforge once.** Download the [official Windows installer](https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Windows-x86_64.exe). Run it, choose **Just Me**, keep the suggested folder and Start menu shortcuts, and finish. Leave the advanced options at their defaults.
2. **Unpack SolarLab.** Open **Downloads** in File Explorer. Right-click the project ZIP, choose **Extract All**, then **Extract**. Move the extracted project folder to a location you will keep, such as your personal home folder. A short local path works best.
3. **Start SolarLab.** Open the folder containing `app.py`. Double-click **Start-SolarLab.cmd**. If Windows hides file extensions, select **View → Show → File name extensions** or look for the file whose type is **Windows Command Script**.
4. A text window opens. Leave it open and continue to [first sign-in](#first-sign-in).

**If the launcher cannot find Miniforge**, open **Miniforge Prompt** from the Start menu. Type `cd /d` followed by a space, drag the extracted SolarLab folder into the prompt, and press Enter. Then run the command below. If your computer blocks downloaded scripts, check the source with the owner or your IT team. Keep security protections on.

```bat
python start_local.py
```

## macOS

1. **Install Miniforge once.** Open **Apple menu → About This Mac**. If **Chip** says Apple M1, M2, M3 or another M-series chip, use the [Apple silicon installer](https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-MacOSX-arm64.pkg). If **Processor** says Intel, use the [Intel installer](https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-MacOSX-x86_64.pkg). Open the package and follow the installer.
2. **Unpack SolarLab.** In Finder, double-click the project ZIP if it has not already expanded. Move the folder containing `app.py` to **Documents**. Rename that folder **SolarLab** for the command below. If you already have a folder with that name, keep it and use the drag-and-drop method instead.
3. **Start SolarLab.** Press **Command + Space**, type **Terminal**, press Return. Copy this one line into Terminal and press Return.

```bash
bash "$HOME/Documents/SolarLab/Start-SolarLab.command"
```

**Any folder name works.** You can instead type `bash` followed by a space, drag **Start-SolarLab.command** from Finder into Terminal and press Return. This also works for the existing development checkout. Continue to [first sign-in](#first-sign-in).

## Linux

For a desktop Linux installation such as Ubuntu on a 64-bit Intel or AMD computer. Use your normal account.

1. **Install Miniforge once.** Download the [official x86-64 Linux installer](https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh). In your file manager, open Downloads, right-click a blank area and choose **Open in Terminal**. Run the following command, read the installer prompts and accept the default installation folder.

```bash
bash Miniforge3-Linux-x86_64.sh
```

2. **Unpack SolarLab.** Right-click the project ZIP and choose **Extract Here**. Move the extracted folder into your home directory. Open the folder containing `app.py`, then open a terminal there.
3. **Start SolarLab** with the command below and continue to [first sign-in](#first-sign-in).

```bash
bash Start-SolarLab.command
```

## First sign-in

The launcher does most of the setup. You may see several screens of package names. Wait for each prompt. **Type answers in the text window**, pressing Enter after each one.

| What appears | What to do |
| --- | --- |
| Conda asks whether to proceed | Check the proposed environment is `residential_solar_platform`. Type `y` to prepare it. If it already exists, SolarLab reuses it. Never agree to remove an existing environment. |
| Continue with installation? | Type `y` to install the required packages. This can take several minutes. Keep the window open while files download. |
| Administrator username | Choose your own SolarLab username. Use 1–64 letters A–Z, numbers, dots, underscores or hyphens. This is an account inside SolarLab, separate from your computer and GitHub logins. |
| New password / Confirm new password | Enter a unique password of 15–1,024 characters twice. No letters or dots appear while you type. Store it in your password manager. |
| Open http://127.0.0.1:8050/ | The browser should open automatically. If it doesn't, click [Open SolarLab](http://127.0.0.1:8050/) on this computer. Enter the SolarLab username and password you just chose. |

**You are ready when you see Overview and the navigation menu.** The address `127.0.0.1` means this computer. The address works only while the app is running. No public website is created.

### Try the example before using your own data

1. Open **Household Demand**. Set the expected interval to **30 minutes**. Choose the file `docs/examples/demand.csv` inside the extracted folder.
2. Check for **4 readings**, **2.00 kWh** total consumption and **1.40 kW** peak demand.
3. Follow the [two-hour exercise](README.md#two-hour-exercise) to add the supplied weather file, solar panels, battery and electricity prices. No external weather account or household records are needed.

## Daily commands

| Task | What to do |
| --- | --- |
| Start again | Windows users double-click **Start-SolarLab.cmd**. Mac and Linux users repeat their start command above. Keep the text window open. |
| Reopen the dashboard | Visit [http://127.0.0.1:8050/](http://127.0.0.1:8050/) in the same browser. |
| Save your study | In **Saved Scenarios**, name the project and save it. Export JSON for a private backup. A refresh or closing a tab can lose unsaved work. |
| Stop | Sign out, click the text window and press **Ctrl+C** (also on Mac). If Windows asks to end the batch job, type `Y` and press Enter. Closing only the browser leaves the app running. |
| Update | Export private JSON backups first. Stop the app. Extract a fresh project ZIP into a new folder and use its launcher. Keep the same computer account, browser profile and address. Keep your old folder until you verify the new copy. |
| Recover a password | Follow [password reset](#password-reset) below. Do not delete the account database. |

The launcher checks the required package versions each time. After setup, ordinary local use with CSV weather works offline. Downloading online weather or installing updates needs internet access.

## Troubleshooting

| What went wrong | What to try |
| --- | --- |
| I only see a ZIP or the launcher can't find files | Extract all files. Open the inner folder containing `app.py` and both launchers. Avoid launching from a ZIP preview. |
| Miniforge cannot be found | Reopen your terminal after installation. For an unusual installation path, use the manual steps below in a Conda-enabled prompt. |
| Package installation stopped | Check internet access and available disk space, then run the same launcher again. If a package has no compatible version, check the platform notes below. Keep the full error text, excluding passwords or private data. |
| I see a blank password prompt | Type your password and press Enter. Invisible typing is deliberate. Repeat it at the confirmation prompt. |
| Port 8050 is busy | Check for an earlier SolarLab window. Stop it with Ctrl+C, or use the private stop command if you previously enabled phone access. Leave any unfamiliar process alone. |
| The browser says it cannot connect | Check the text window for errors. Use the exact local link above on the computer running the app. Wait for the address to appear. |
| I cannot sign in | Use the SolarLab account created on this computer. After repeated failures wait for the temporary limit to clear. Use password reset if needed. |
| Account folder permissions error | Use the same normal computer account, a local home folder and, on Windows, NTFS. Keep the account folder private. Avoid administrator mode or shared drives. |
| My saved projects are missing | Reopen the original browser profile and exact address. Another device, a private tab and a different address have separate libraries. Import a saved JSON backup. |

## Password reset

Stop SolarLab. On Windows, open **Miniforge Prompt** and navigate to the project as in the Windows section. On Mac or Linux, open a Conda-enabled terminal in the project folder. Run these two lines, one at a time.

```bash
conda activate residential_solar_platform
python scripts/reset_password.py
```

Enter your existing username and the new password twice. Restart SolarLab. The account keeps its identity and all old sign-ins expire. [More about account recovery](AUTHENTICATION.md)

## Optional access from another device

**Skip this section if you use SolarLab on one computer.** Tailscale is an optional way to reach a running Mac from an approved phone, tablet or second computer. It creates a private connection between your devices. SolarLab still requires its own login.

Start with the [private access guide](TAILSCALE_SETUP.md) only if you want this feature. After setup, stop the ordinary local launcher. From the Mac project folder use **one command at a time**.

| Task | Command |
| --- | --- |
| Start the Mac app and private HTTPS access | `./solarlab start` |
| Find the private address to open on the other device | `./solarlab status` |
| Stop that private connection and the app | `./solarlab stop` |

Keep the Mac awake. The private control script uses Unix tools and is separate from local Windows setup. Do not change the listening address, enable Funnel or open a router port.

## Compatibility and manual setup

The local desktop path targets Python 3.12.4 or later in the 3.12 series. The project has been tested on an Apple silicon Mac. The native Windows and Linux instructions still need testing on those systems. Other processors and older operating systems depend on [Miniforge availability](https://github.com/conda-forge/miniforge) and compatible Python packages. The project does not promise support for every device.

For an existing Conda installation, open a terminal in the project folder and run `python start_local.py` from a Conda environment. The desktop launcher uses `residential_solar_platform`. If you prefer to manage that environment yourself, run `conda env list`. **Only on a new machine where the environment is missing**, run the following once.

```bash
conda create --name residential_solar_platform python=3.12 pip packaging
```

Then run the following lines from the project folder. Skip account creation if a login already exists.

```bash
conda activate residential_solar_platform
python -m pip install -r requirements.txt
python -m pip check
python scripts/create_user.py
python app.py
```

Open [SolarLab locally](http://127.0.0.1:8050/). Use Ctrl+C to stop. To verify a checkout with the server stopped, run `python -m pytest -v` in the same environment. See [architecture and tests](ARCHITECTURE.md) for details.

### Configuration

- The local address stays fixed at `127.0.0.1:8050`. No configuration file edits are required.
- Sessions expire after 30 minutes idle or 12 hours overall. Advanced users can set `SOLARLAB_SESSION_HOURS` to a whole number from 1 to 168 before launch.
- Choose the site, roof, battery, tariff, currency, project life and sizing assumptions inside the [dashboard](USER_GUIDE.md). The example values are for learning.
