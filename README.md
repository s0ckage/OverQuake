# OverQuake 1.0.4

Competitive FPS client and replay editor based on Quake Zero. Requires your own installed copy of Steam App 282440.

## Install

1. [Download the x64 Update](https://github.com/s0ckage/OverQuake/releases) for your platform. Check the archive against `SHA256SUMS.txt` and extract it into a new folder.
2. On Windows run `OverQuake.exe`. On Linux install SDL3, Python 3.11 or later, Tk, Pillow and Zenity. From the extracted directory run `./install.sh --verify` and then `./install.sh`. Start `overquake` in the installation directory.
3. Keep Steam running. For a custom library set `QL_PATH` to the game folder containing `baseq3/pak00.pk3`. The launcher prepares the files locally.

Use **Players** and **Video** to adjust models and graphics. Replays can use maps already installed through Steam Workshop.

[GPL v2](https://github.com/s0ckage/OverQuake/blob/v1.0.4/COPYING.txt) | [Credits and licenses](https://github.com/s0ckage/OverQuake/blob/v1.0.4/THIRD-PARTY.md)

[Architecture and release procedure](ARCHITECTURE.md)

## Client updates

Close the game and choose **Update** in the launcher. It verifies the signed download before installation. Keep your profiles and recordings backed up. For a fresh install extract the full Update archive to a new writable folder. Private drafts are excluded from the update channel.
