#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A minimal launcher-free engine entry point for source builds.
set -eu
cd "$(dirname "$0")"
base="$(pwd -P)"
data="${XDG_DATA_HOME:-$HOME/.local/share}/overquake/profile"
mkdir -p "$data/baseqz"
export LD_LIBRARY_PATH="$base${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export QUAKEZERO_LAUNCHER=1
exec ./quakezero.x86_64 +set fs_basepath "$base" +set fs_homepath "$data" "$@"
