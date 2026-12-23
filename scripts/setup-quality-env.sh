#!/usr/bin/env bash
# Provision the repository environment created by the Forge bootstrap.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

unset PYTHONHOME PYTHONPATH
export VIRTUAL_ENV="$PWD/.venv-quality"
export PATH="$VIRTUAL_ENV/bin:$PATH"
test -x "$VIRTUAL_ENV/bin/forge-ci"

if [[ -n ${TERMUX_VERSION:-} || ${PREFIX:-} == */com.termux/files/usr ]]; then
    pkg install ruff python-pillow
    ci/forge setup-tools
    python -I -m forge_ci.provision --native pillow -- -e '.[dev,quality-termux,api,moon,radar]'
    python -I -m forge_ci.environment_health --record
else
    ci/forge setup --extra dev --extra quality --extra api --extra moon --extra radar
fi
