#!/bin/sh
set -eu
cd "$(dirname "$0")"
(cd app && sha256sum -c SHA256SUMS.txt)
if [ "${1:-}" = --verify ]; then echo "Package verified"; exit; fi
if [ "$(uname -m)" != x86_64 ]; then echo "Requires Linux x86-64"; exit 1; fi
prefix="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$prefix/overquake/1.1.7"
case "$prefix" in /*) ;; *) echo "XDG_DATA_HOME must be absolute"; exit 1;; esac
case "$prefix" in *[!a-zA-Z0-9_./\ -]*) echo "Unsupported desktop path. Run app/overquake directly."; exit 1;; esac
mkdir -p "$prefix/overquake" "$prefix/applications"
verify_install() {
  [ -d "$1" ] && [ ! -L "$1" ] &&
  [ -x "$1/overquake" ] && [ -x "$1/quakezero.x86_64" ] &&
  cmp -s app/SHA256SUMS.txt "$1/SHA256SUMS.txt" &&
  (cd "$1" && sha256sum -c -) < app/SHA256SUMS.txt
}
if [ -e "$dest" ] || [ -L "$dest" ]; then
  verify_install "$dest" || { echo "Existing v1.1.7 differs. Move that folder aside before installing."; exit 1; }
else
  stage=$(mktemp -d "$prefix/overquake/.install.XXXXXXXX")
  cp -R app/. "$stage/"
  chmod 755 "$stage/overquake" "$stage/quakezero.x86_64"
  verify_install "$stage" || { echo "Copied files failed verification."; exit 1; }
  mv -T "$stage" "$dest"
fi
cat > "$prefix/applications/overquake.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=OverQuake v1.1.7
Exec="$dest/overquake"
Icon=$dest/overquake.svg
Terminal=false
Categories=Game;ActionGame;
EOF
echo "Installed $dest/overquake"
if command -v ldd >/dev/null && ldd "$dest/quakezero.x86_64" | grep 'not found'; then
  echo "Install missing libraries before playing. SDL3 is required."
fi
