#!/bin/sh
# Record the SHA-256 of the release wheel so plugins/reapermap/bin/setup can verify its download.
# Usage: scripts/pin-wheel.sh dist/privrepomap-<version>-py3-none-any.whl
set -eu
[ "$#" -eq 1 ] || { echo "Usage: $0 WHEEL" >&2; exit 2; }
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
shasum -a 256 "$1" | cut -d' ' -f1 > "$root/plugins/reapermap/wheel.sha256"
cat "$root/plugins/reapermap/wheel.sha256"
