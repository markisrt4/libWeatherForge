#!/usr/bin/env bash
# Exercise each installed distribution without the editable quality environment.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset PYTHONHOME PYTHONPATH
version=$(python -I -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dashboard="$PWD/component_test/weatherforge_tui.py"
for artifact in "$PWD/dist/libweatherforge-$version"{-py3-none-any.whl,.tar.gz}; do
    test -s "$artifact"
    env_dir="$tmp/$(basename "$artifact")-env"
    python -I -m venv "$env_dir"
    (
        cd "$tmp"
        py="$env_dir/bin/python"
        "$py" -m pip install --no-cache-dir "$artifact[api,moon,radar]"
        "$py" -m pip check
        "$py" -I -c 'import sys, importlib.metadata as m, weatherforge.radar.radar_palette
if m.version("libweatherforge") != sys.argv[1]:
    raise SystemExit("Installed version differs from project version")' "$version"
        "$py" "$dashboard" --run offline --output-dir "$env_dir/probes"
    )
done
