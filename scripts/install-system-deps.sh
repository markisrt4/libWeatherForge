#!/usr/bin/env bash
# Install or check the native tools used by HRRR tile rendering.
set -euo pipefail

case "${1:-}" in
    "") check_only=false ;;
    --check) check_only=true ;;
    -h|--help)
        printf '%s\n' 'Usage: bash scripts/install-system-deps.sh [--check]'
        exit 0
        ;;
    *)
        printf '%s\n' 'Usage: bash scripts/install-system-deps.sh [--check]' >&2
        exit 2
        ;;
esac
if (( $# > 1 )); then
    printf '%s\n' 'Usage: bash scripts/install-system-deps.sh [--check]' >&2
    exit 2
fi

check_gdal() {
    local tool formats
    for tool in gdalinfo gdal_translate gdalwarp; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            printf 'Missing native tool: %s\n' "$tool" >&2
            return 1
        fi
    done
    if ! formats=$(gdalinfo --formats) || ! grep -Eq '^[[:space:]]*GRIB[[:space:]]' <<< "$formats"; then
        printf '%s\n' 'gdalinfo could not confirm GRIB support.' >&2
        return 1
    fi
    gdalinfo --version || return 1
    printf '%s\n' 'Native HRRR dependencies are available.'
}

if check_gdal; then
    exit 0
fi
if "$check_only"; then
    exit 1
fi

if [[ -n ${TERMUX_VERSION:-} || ${PREFIX:-} == */com.termux/files/usr ]]; then
    pkg install gdal
elif [[ $(uname -s) == Linux ]] && command -v apt-get >/dev/null 2>&1; then
    apt=(apt-get)
    if (( EUID != 0 )); then
        apt=(sudo apt-get)
    fi
    "${apt[@]}" update
    "${apt[@]}" install gdal-bin
else
    printf '%s\n' 'Install GDAL with GRIB support using your OS package manager, then rerun with --check.' >&2
    exit 1
fi

check_gdal
