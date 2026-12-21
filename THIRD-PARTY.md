# OverQuake v1.0.1 credits and licensing

Based on Classic MenuFix f54820b, Quake Zero fdc22bf and id Software's Quake III Arena.
See COPYING.txt, id-readme.txt and the original file headers. Retain all notices.
The GPL text covers the applicable code. Media has separate terms.

See overquake/LICENSES in source or LICENSES alongside the launcher.

* SDL3, curl, libogg, libvorbis, Opus and opusfile notices are under code/.
  This software is based in part on the work of the Independent JPEG Group.
  See code/libjpeg-turbo/LICENSE.md and README.ijg, and zlib.txt.
* Barlow and Liberation Sans include their OFL notices in pak01.pk3.
  Windows includes CPython, Pillow and Microsoft runtime components.
  See CPython.txt, Pillow.txt, VC143-Redist.txt and runtime/.
* The OpenVampArena effects in pak01.pk3 include their credits and derivation
  records in licenses/ova_gore. See ASSET_SOURCES.md, ANIMATED_GORE_SOURCE.json,
  UPSTREAM_CREDITS.txt and LICENSE_VERIFICATION.json for the named sources.
  The eight splash masks in this version are generated from mathematical
  shapes by overquake/procedural_blood.py. See PROCEDURAL_MASKS.json for
  the exact inputs and output hashes. No previous user-supplied blood images
  or their grayscale derivatives are included in this archive.
* Quake Live is a separate Steam game. Its pak00.pk3, extracted assets,
  derived models and material caches are excluded. Never share the profile.
  The optional Steam Workshop dlc_gibs files from the upstream source tree are excluded from this revision and its release archives.
  No endorsement by the original developers is implied.

Source and build instructions for OverQuake 1.0.1 are tracked at
https://github.com/s0ckage/OverQuake/tree/v1.0.1.


## Desktop components

- OverQuake Desktop, its operating system entry points and its interface are independent project work. See LICENSES/DESKTOP.txt in the distribution. The icon is the OverQuake design from overquake/strike.py and misc/overquake.ico.
- The game, updater, import tool and their notices retain their source terms. The command reference is an engine work generated from code/qcommon/cmd_help.c and cvar_help.c by overquake/build_reference.py. It is distributed separately under the engine license. See COPYING.txt.
- CPython and the Tkinter standard library use the Python license. See LICENSES/CPython.txt. The Windows launcher additionally uses Tcl/Tk 8.6.12 with its original notices in LICENSES/tcl-license.txt and LICENSES/tk-license.txt. Windows system APIs are provided by the operating system. The bootstrap is compiled with Microsoft Visual C++.
- Pillow is used by the external material preparation program. Its notice and the redistributable runtime terms are included in the Windows client. Linux uses system packages.
- Quake Club is an optional public server directory. Steam supplies its own sign-in, friends window and server browser. The desktop launcher does not redistribute any Steam SDK or game assets.

For the interface and installation layout see [LAUNCHER.md](LAUNCHER.md).

## Headphone filters and player material

The data and original attribution in content/pak01/sound/hrtf come from the upstream engine content.
The KEMAR measurements are by Bill Gardner and Keith Martin, MIT Media Lab, 1994.
See [MIT KEMAR](https://sound.media.mit.edu/resources/KEMAR.html) and the bundled KEMAR-MIT.txt for the terms and filter processing.

The view-dependent two-tone mask is OpenVampArena's original CC0-1.0 mask converted to alpha.
See content/pak01/licenses/ova_player_twotone for the source and transformation. The engine uses local model surfaces and supplies the material. No player textures are bundled with this mask.
