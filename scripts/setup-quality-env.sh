#!/usr/bin/env bash
# Install quality dependencies into an already activated Forge CI environment.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if ! command -v forge-ci >/dev/null || [[ -z ${VIRTUAL_ENV:-} ]]; then
    printf '%s\n' 'Activate an isolated environment with Forge CI installed first.' >&2
    exit 1
fi

if [[ -n ${TERMUX_VERSION:-} || ${PREFIX:-} == */com.termux/files/usr ]]; then
    pkg install ruff python-pillow
    forge-ci setup-tools
    python -I -m forge_ci.provision --native pillow -- -e '.[dev,quality-termux,api,moon,radar]'
    python -I -m forge_ci.environment_health --record
else
    forge-ci setup --extra dev --extra quality --extra api --extra moon --extra radar
fi
