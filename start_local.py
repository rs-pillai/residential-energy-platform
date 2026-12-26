"""Beginner entry point. Standard library only until the project environment is ready."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
ENV = "residential_solar_platform"


def enter_environment():
    """Use Conda's activation and inherit the terminal for hidden password entry."""
    prefix = Path(sys.prefix)
    if prefix.name == ENV and (prefix / "conda-meta").is_dir():
        return
    if os.environ.get("SOLARLAB_ENTERING_ENV"):
        raise SystemExit(f"Could not activate {ENV}. See docs/INSTALL.md.")
    base_exe = prefix / ("Scripts/conda.exe" if os.name == "nt" else "bin/conda")
    conda = os.environ.get("CONDA_EXE") or str(base_exe)
    if not Path(conda).is_file():
        raise SystemExit("Open a Miniforge or Anaconda prompt and follow docs/INSTALL.md.")
    environments = json.loads(subprocess.check_output([conda, "env", "list", "--json"]))
    if not any(Path(p).name == ENV for p in environments["envs"]):
        print("First use: Conda will prepare Python for SolarLab. Confirm the package plan with y.",
              flush=True)
        # Let Conda ask before creating anything. Never replace an existing environment.
        subprocess.run([conda, "create", "--name", ENV, "python=3.12", "pip", "packaging"], check=True)
    child = subprocess.run([conda, "run", "--no-capture-output", "--name", ENV,
                            "python", "-s", "start_local.py"],
                           env={**os.environ, "SOLARLAB_ENTERING_ENV": "1"})
    raise SystemExit(child.returncode)


def prepare_packages():
    from importlib.metadata import PackageNotFoundError, version
    from packaging.requirements import Requirement

    pending = []
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        req = Requirement(line)
        if req.marker and not req.marker.evaluate():
            continue
        try:
            if version(req.name) in req.specifier:
                continue
        except PackageNotFoundError:
            pass
        pending.append(req.name)
    if pending:
        print(f"SolarLab needs to install or update {len(pending)} packages in {ENV}.")
        if input("Continue with installation? [y/N] ").strip().lower() not in {"y", "yes"}:
            raise SystemExit("Installation cancelled. Run the launcher again to continue.")
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], check=True)
        subprocess.run([sys.executable, "-m", "pip", "check"], check=True)


def ensure_account():
    from auth import models
    from scripts.account import manage

    try:
        with models.connect(models.HOME) as db:
            if db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
                return
    except FileNotFoundError:
        pass
    print("Create your SolarLab login. Choose a username and a password of at least 15 characters.")
    print("Nothing appears while typing the password. Press Enter after each answer.")
    manage(create=True)


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Start SolarLab without command-line arguments.")
    os.chdir(ROOT)
    enter_environment()
    if sys.version_info[:2] != (3, 12) or sys.version_info < (3, 12, 4):
        raise SystemExit(f"Check {ENV}. SolarLab needs Python 3.12.4 or a later 3.12 release.")
    prepare_packages()
    ensure_account()
    print("Starting SolarLab on this computer...", flush=True)
    from app import start
    start(open_browser=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("SolarLab stopped.")
    except (EOFError, subprocess.CalledProcessError, ImportError, sqlite3.Error, OSError) as exc:
        if isinstance(exc, (sqlite3.Error, PermissionError)):
            message = "Check access to your local account folder. Do not delete your login database."
        elif isinstance(exc, OSError) and exc.errno in (48, 98, 10048):
            message = "Port 8050 is busy. Close your previous SolarLab session before starting again."
        else:
            message = "Check your installation, internet connection and the troubleshooting guide."
        raise SystemExit(f"{message} See docs/INSTALL.md.") from None
