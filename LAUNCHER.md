# OverQuake Desktop 1.1.0

The optional desktop front end is an independent program supplied in the client archive. The engine, game modules and command-line tools in this repository are built without the desktop program. The two programs share neither a process nor linked code. The original platform launcher is not a build input.

## Start and profiles

Start OverQuake.exe on Windows or overquake on Linux. The identity shown on Windows comes from the local Steam ActiveUser indicator and matching display name. The Linux label describes the most recent account and cannot prove a live session. Steam and the installed game remain responsible for authentication and online access. The launcher never asks for a Steam password, API key or ticket.

The game directory must be in a registered Steam library with a matching app manifest and baseq3/pak00.pk3. QL_PATH selects among detected installations. Local material preparation reads from that directory and writes to the user profile. Do not redistribute profiles, prepared data or recordings containing third-party content.

Windows profiles live in profiles/quakezero. Linux profiles live under the XDG data directory in overquake/profile. The desktop preferences file is desktop.json. The engine owns baseqz. An import backs up any earlier oq-import.cfg and selects Custom. Named profiles take precedence over imported graphics options. The active renderer can be Vulkan, OpenGL 2 or OpenGL 1. The same engine binary supports all three.

## Using the client

- Play opens the main menu. Name, Player and HUD Editor open local dialogs without starting a game. Edit custom scripted layouts in the game.
- Home and Servers use the [public server directory](https://ql.syncore.org/apidoc/) and fall back to [Quake Club](https://quakeclub.com/docs/api). The list is a snapshot. Use #ca or #minqlx for exact tags and add words for a map, name or location. Direct connections and favorites still work without a directory.
- Hover to send a single A2S_INFO query to the public game endpoint and measure round trip time. Team information, where available, comes from the directory's rankings service. The directory and game endpoint can see the requesting IP address. Scores are distinct from kills and deaths. Missing fields are left blank or marked with a dash. Shift and the mouse wheel page through longer rosters.
- Demos lists recordings in the local profile and, for an identified active Windows account, in the associated game folder. Open demo imports an external file using a safe local filename. The engine handles map lookup.
- Commands searches the separately generated engine reference. Double-click copies a command name. It does not execute commands.
- Settings controls the startup update check, server directory and language. Update client starts the same standalone signature-verifying program used at startup. Only stable published releases are available to the normal client.
- Command line options include --competitive, --visibility, --normal, --cinema, --custom, --match, --balanced, --renderer vulkan, --opengl2, --opengl1, --hud, --vanilla, --pql, --connect HOST:PORT, --demo FILE and --update. Additional engine arguments follow the launcher options. The program manages installation and profile paths.

## Component boundaries

The Windows bootstrap starts the isolated Python desktop entry point. Linux uses a shell entry point and system Python. Tk draws the window. Desktop files are subject to LICENSES/DESKTOP.txt in the installed client. The emblem is the project's own icon, also used for the game. No earlier launcher banner or command database is used.

The desktop starts independent executables for the game, the installer and the profile conversion tools. Files and ordinary command arguments form the interface. The desktop neither imports engine code nor loads a Steam library. The engine's existing compatibility environment flag avoids a second launcher handoff. A launcher exit signal on Windows allows the updater to wait before replacing files.

The launcher does not own update authority. Never introduce a shortcut around the updater or a fallback to another project's releases. See [release operations](RELEASE-OPERATIONS.md).

Closing before a launch preserves the selected graphics preset. An unrelated profile edit cannot supersede it. After a successful game session the desktop reads back the active preset when the game has written its profile.

## Language

Use the flag at the top right or open Settings. System follows the Windows
display language or the Linux message locale. Choose English, Deutsch,
Français, Italiano or Español to override it. The launcher remembers your
choice, renderer and graphics preset after closing.

## Local editing

The Input and profile commands operate on local files. Weapons previews read the local Quake Live installation and do not import game content. The launcher is a standalone program. It uses the installed engine and does not link against its modules.

## Launcher controls

- In **Input**, switch acceleration on or off and adjust strength, power, offset and the sensitivity cap. A cap of zero removes the limit. **Chat binds** adds coloured messages for public or team chat. Apply each message, then save Input.
- Open **Weapons** > **Weapon CFG**. Select a row and insert commands using the mouse, zoom or weapon menus. For example, put `cg_fov 105; sensitivity 3` in the Railgun row. The common row runs first. The weapon row overrides it. Mouse, FOV and weapon position settings return to their previous values when no longer specified. Other console commands can have lasting effects. Only run scripts you trust.
- **Crosshair** stores per-weapon designs independently. Weapon CFG shows the saved design. No extra script is needed.
- Playing, joining or opening a recording can cancel the update check. Installations you approved must finish before you play.

**Player name** shows your Steam name and a live colour preview. Select text and pick a colour, or insert characters from the Unicode picker. This changes the local in-game name only. Choose **Use Steam name** to reset it. Server rules and fonts may limit what other players see.

## HUD files and graphics preview

Save an editable Quake Live HUD as a list (.txt) with its .menu files. Keep them together in the profile HUD directory. Load previews a list or an individual menu. Save applies the selection through cg_hudFiles. Back up both files before changing them. If a menu goes missing, the built-in HUD is available.

Graphics preview renders a fresh local scene with the selected renderer, preset, HUD and shotgun. The shotgun crosshair takes priority over the global one. Arbitrary scripts and network connections are excluded from the scene. In the server browser, enter multiple terms and press Enter or select Filter.

## Desktop 1.1.0 checks

Click the player model control for the grid of installed heads. Each role
retains its own choice. The skin selector remains independent. The weapon
viewer hides the shotgun sight beam. The Cvar Guide reads desktop/cvars.json
without executing commands. Click a server column to order the results and
click again to reverse. Unknown pings stay below measured pings. Measurements
use at most three concurrent probes. Keep a selected server by its address
when the list changes. Test the header with and without the banner.

## 1.1.1

The 1.1.1 updater recognizes the legacy and short archive names. The preset table keeps the existing Custom slot order. Retain local profiles when changing graphics presets.

## Renderer and profile readback

The launcher reads repconfig.cfg followed by qzconfig.cfg. Backup files
are ignored. A newer qzconfig.cfg with a supported renderer supersedes an
older launcher selection. Verify the first-run window, graphics profile,
Custom readback and renderer after restarting the desktop application.

## Work in progress

While the launcher checks updates, loads the server list, prepares assets or opens an editor, a wait panel replaces the controls. Continue in the separate updater or editor window when prompted. Input during the wait is discarded. The launcher restores its controls after all pending jobs finish.
