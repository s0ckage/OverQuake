#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu

source_root=$(realpath "${1:?source checkout required}")
output=$(realpath -m "${2:?output directory required}")
jobs=${OQ_BUILD_JOBS:-6}
mkdir -p "$output"
test "$(df -Pk "$output" | awk 'NR == 2 { print $4 }')" -ge 31457280
trap 'df -h "$output"' EXIT

cd "$source_root"
cmake -S code/SDL3 -B "$output/sdl-build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$output/sdl" -DCMAKE_INSTALL_LIBDIR=lib \
    -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST_LIBRARY=OFF
cmake --build "$output/sdl-build" --parallel "$jobs"
cmake --install "$output/sdl-build"
PKG_CONFIG_PATH="$output/sdl/lib/pkgconfig" make release -j"$jobs" \
    BUILD_DIR="$output/engine" BUILD_SERVER=0

result="$output/result"
mkdir -p "$result/baseqz"
built="$output/engine/release-linux-x86_64"
cp "$built/quakezero.x86_64" "$built"/opengl[12]x86_64.so "$built/vulkanx86_64.so" "$result/"
cp -L "$output/sdl/lib/libSDL3.so.0" "$result/"
cp "$built"/baseqz/*.pk3 "$result/baseqz/"
(
    cd "$result"
    LD_LIBRARY_PATH="$PWD" ldd ./quakezero.x86_64 > ldd.txt
    ! grep 'not found' ldd.txt
    find . -type f ! -name SHA256SUMS.txt -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS.txt
)
tar -C "$result" -czf "$output/oq-linux-x64-development.tar.gz" .
