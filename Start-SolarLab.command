#!/usr/bin/env bash
# Local desktop launcher. Also run with: bash Start-SolarLab.command
set -eu
cd -- "$(dirname -- "$0")"
for base in "${CONDA_PREFIX:-/nonexistent}" "$HOME/miniforge3" "$HOME/miniconda3" \
            "$HOME/anaconda3" /opt/miniforge3 /opt/miniconda3 /opt/anaconda3; do
    if [[ -x "$base/bin/python" && ( -x "$base/bin/conda" || "$base" == */envs/residential_solar_platform ) ]]; then
        exec "$base/bin/python" -s start_local.py
    fi
done
echo "Install Miniforge first. If you already have Conda, open its terminal and run python start_local.py in this folder."
exit 1
