# OVERQUAKE V3

Private x86-64 test build. Requires your own Steam installation of Steam App 282440.
Extract the entire Windows ZIP into a new directory and run OVERQUAKE.exe.
The client excludes proprietary Steam App 282440 files and personal weapon caches.

## Linux
Install SDL3 (libSDL3.so.0), Vulkan or OpenGL drivers and Steam. Extract the
Linux archive, enter the directory containing install.sh and run

    ./install.sh --verify
    ./install.sh
    ~/.local/share/overquake/v3/overquake --match

The application menu uses Zenity if installed. Without Zenity the default is
Match. Other options include --balanced, --cinema and --update. For custom
Steam libraries set QL_PATH to the Steam App 282440 directory containing baseq3.
Use +set cl_renderer opengl2 to override Vulkan. Profiles stay in
$XDG_DATA_HOME/overquake/profile (default ~/.local/share/overquake/profile).
The update checker requires Python 3. GitHub CLI with repository access is
required for private builds. Downloads are checked against the GitHub SHA-256.
Close the game and extract the new release separately.

## Multiplayer
Match uses uncapped rendering and reduces postprocessing. com_oqLatency 1 enables
foreground scheduling and packet timing. Use com_oqLatency 0 for comparison.
Measure with frametimes 2000 and oq_usercmdStats. Protocol and packet limits
are unchanged. Modified content is subject to server rules. Public servers
and Linux runtime behavior have not been validated in this build.

## Building
Use overquake/build_linux.sh for the native engine or overquake/build_windows.ps1 for Windows. See the [desktop interface](../LAUNCHER.md).
Ship the matching modules in baseqz/qzbin.pk3. Use overquake/start-linux.sh
as overquake alongside the engine and overquake/update_client.py at the launcher
root. Retain upstream attribution and licenses. See BUILD-V2.md for assets.
