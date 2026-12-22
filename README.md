# OverQuake 1.0.10

Competitive FPS client and replay editor for Quake Live.

## Online play and anti-cheat

**Play online at your own risk.** OverQuake is an independent client based on Quake Zero. It requires your own [Quake Live installation](https://store.steampowered.com/app/282440/Quake_Live/). Do not assume approval by Valve or id Software. The maintainer knows of no confirmed VAC ban attributable to OverQuake. This is no guarantee against bans or other penalties. Read [Valve's VAC guidance](https://help.steampowered.com/en/faqs/view/571A-97DA-70E9-FF74) and check server and tournament rules. If in doubt, use the official client.

OverQuake follows Quake Zero's approach to client-side rendering with additional visibility safeguards. In regular matches lightning beams retain their shader opacity, explosion materials marked `nopicmip` keep their detail, and player outlines respect depth and skip invisible players. These measures do not establish exact visual parity with Quake Live.

[OverQuake source and installation](https://github.com/s0ckage/OverQuake) | [OpenVampArena](https://github.com/s0ckage/OpenVampArena) (standalone game)

Optional Quake Live Workshop items include [Weapons](https://steamcommunity.com/sharedfiles/filedetails/?id=3860461630) and [Two Tone Flesh (Gibs)](https://steamcommunity.com/sharedfiles/filedetails/?id=3860922386) (public listing pending).

## Install

1. [Download the x64 Update](https://github.com/s0ckage/OverQuake/releases) for your platform. Check the archive against `SHA256SUMS.txt` and extract it into a new folder.
2. On Windows run `OverQuake.exe`. On Linux install SDL3, Python 3.11 or later, Tk, Pillow and Zenity. From the extracted directory run `./install.sh --verify` and then `./install.sh`. Start `overquake` in the installation directory.
3. Keep Steam running. For a custom library set `QL_PATH` to the game folder containing `baseq3/pak00.pk3`. The launcher prepares the files locally.

Use **Players** and **Video** to adjust models and graphics. Replays can use maps already installed through Steam Workshop.

[GPL v2](https://github.com/s0ckage/OverQuake/blob/v1.0.10/COPYING.txt) | [Credits and licenses](https://github.com/s0ckage/OverQuake/blob/v1.0.10/THIRD-PARTY.md)

[Architecture and release procedure](ARCHITECTURE.md)

## Crosshair

Open **Crosshair** in the launcher. Edit **Global** or select a weapon to override its settings. **Use global** removes that weapon's override. Save before starting the game.

- Choose **Pixel cross** for length, thickness, gap, center dot and T shape. Set fill and outline colors, opacity and border width. Integer scale 1 to 4 keeps edges sharp.
- Choose **Save PNG template** and edit the transparent image on its 28 by 28 grid. Paint the fill white and the border red. Leave out red for an automatic border. **Import PNG** reads a square image locally. The mask replaces the arm and dot geometry. Adjust color, opacity and scale in the editor. No image is uploaded.

## Client updates

Close the game and choose **Update** in the launcher. It verifies the signed download before installation. Keep your profiles and recordings backed up. For a fresh install extract the full Update archive to a new writable folder. Private drafts are excluded from the update channel.

## Controls and profiles

Use **Input** to bind movement, weapons and mouse buttons. Choose **CFG** to open the active game configuration or **Autoexec** to open or create your startup commands. Save edits in the text editor before making changes in the launcher.

**Save as...** exports launcher preferences, local configuration, bindings, HUD settings and autoexec to a private `.oqprofile` file. **Load...** backs up your current settings before restoring. Only load your own trusted files. They can contain personal paths, commands and passwords from your CFG. Keep them private.

Project author and maintainer — **s0cke**

## Launcher controls

- In **Input**, switch acceleration on or off and adjust strength, power, offset and the sensitivity cap. A cap of zero removes the limit. **Chat binds** adds coloured messages for public or team chat. Apply each message, then save Input.
- Open **Weapons** > **Weapon CFG**. Select a row and insert commands using the mouse, zoom or weapon menus. For example, put `cg_fov 105; sensitivity 3` in the Railgun row. The common row runs first. The weapon row overrides it. Mouse, FOV and weapon position settings return to their previous values when no longer specified. Other console commands can have lasting effects. Only run scripts you trust.
- **Crosshair** stores per-weapon designs independently. Weapon CFG shows the saved design. No extra script is needed.
- Playing, joining or opening a recording can cancel the update check. Installations you approved must finish before you play.

**Player name** shows your Steam name and a live colour preview. Select text and pick a colour, or insert characters from the Unicode picker. This changes the local in-game name only. Choose **Use Steam name** to reset it. Server rules and fonts may limit what other players see.
