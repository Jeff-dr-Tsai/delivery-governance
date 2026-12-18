#!/usr/bin/env bash
set -euo pipefail
version='4.36.0'
archive_hash='2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb'
project_root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
destination="${1:-$project_root/.tools}"
if [[ "$(uname -s)" != 'Linux' || "$(uname -m)" != 'x86_64' ]]; then
  printf '%s\n' 'This pinned archive supports Linux x86_64 only.' >&2
  exit 1
fi
mkdir -p -- "$destination"
archive="$destination/lean-$version-linux.tar.zst"
install="$destination/lean-$version-linux"
url="https://github.com/leanprover/lean4/releases/download/v$version/lean-$version-linux.tar.zst"
if [[ ! -f "$archive" ]]; then
  curl --fail --location --proto '=https' --tlsv1.2 "$url" --output "$archive"
fi
printf '%s  %s\n' "$archive_hash" "$archive" | sha256sum --check --status
if [[ ! -d "$install" ]]; then
  tar --zstd -xf "$archive" -C "$destination"
fi
"$install/bin/lean" --version
"$install/bin/lake" --version
printf 'Toolchain directory: %s\n' "$install"
