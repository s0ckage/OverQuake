# OverQuake release operations

## Authority and recovery

The project owner is the only publisher. The offline Ed25519 root authenticates narrowly delegated keys, policy updates and the one-time compatibility envelope. The launcher embeds the public key. Each platform release generates a temporary signing key in memory. The root certificate binds project, repository, version, platform and public key. Discard the signing key after packaging. Never sign a key supplied by a build job.

Keep two verified encrypted age backups on independent offline media. Store each recovery code separately in an owner-controlled password manager and keep an independent recovery copy. Keep the decryption tool and a trusted fingerprint offline too. Never send recovery codes in chat or pass secrets on the command line. Do not put signing material in source, artifacts, logs, CI variables or shared build storage.

On a clean computer install Python 3.12 and create an isolated environment. Install cryptography and pyrage from verified distributions using requirements-release.txt. Check the recovery tool against the separately recorded digest. Run the following command from a local interactive terminal. Use a different empty destination per project.

    python -I restore.py BACKUP.age NEW-DIRECTORY

The helper validates the encrypted archive, proves key possession with a fresh challenge, checks the launcher public key and extracts the tools only. Compare the public fingerprint to an independently recorded copy. Keep the encrypted vault for each signing session. The Windows account, old development paths and development services are unnecessary. Check out the matching reviewed source on the new computer. Use the release tools from that revision in overquake for future versions. The vault contains a bootstrap copy for this release.

If a subordinate key is compromised, suspend publication. Revoke the full public key on every affected platform with the command below. Use the key from the signed delegation, never a private key. Always replace a compromised version with a higher version and a fresh key. A client checks the root-signed policy at installation. It rejects revoked keys, rollback, missing policy, expired records and changes to authorized bytes. Clients that have never observed a new policy may see an older valid authorization until expiry. A signed hash binds the exact bytes during this interval. Existing legacy clients cannot enforce new policy until migrated.

    python -B release.py revoke --vault BACKUP.age --platform Windows --key-id PUBLIC_HEX

Loss of the root requires recovery from an authenticated offline copy. A compromised root invalidates the trust chain. Freeze delivery and distribute a newly pinned launcher over an independently authenticated channel. A lost root without backup cannot authorize an in-place replacement. Restore tests should be repeated after each change in tools, platform or storage.

## Preparing 1.0.1 and later releases

1. Work from a reviewed clean commit. Read ARCHITECTURE.md. Increment the product version, launchers, helper VERSION, platform resources and docs together. Verify the HUD version in both packaged cgame modules against the launcher and release tag. Build unsigned x64 Windows and Linux applications and modules. Keep build jobs separate from authorization. Check all origin records, editable sources, external dependencies, license notices, nested archives and history. Block any private information or unclear rights.
2. Stage complete client files in STAGE/Windows/Client and STAGE/Linux/Client. For Linux use Client/app plus Client/install.sh and Client/README.md. Do not include previous inventories, test keys or runtime state. Make Linux packages on a filesystem preserving file mode bits. Use a fresh output path.
3. Run the following commands from overquake. Enter the recovery code only at the hidden interactive prompt.

    python -B test_update_client.py
    python -B test_release.py
    python -B release.py prepare --stage STAGE --out OUT --vault BACKUP.age
    python -B release.py verify --out OUT

4. Test the signed archives with loopback delivery, temporary profiles, old to bridge, bridge to a separately delegated update and rollback. Compare all personal files, run actual binaries and test compatibility on both operating systems. Keep test releases out of GitHub. The initial Client package supports a clean install and migration from the previous launcher. Subsequent versions use Update so legacy clients can still find the bridge. Never overwrite an earlier release. If an old client cannot authenticate a package, reject it.
5. Only after final owner approval, install GitHub CLI, authenticate interactively as the repository owner, confirm repository visibility, require immutable releases and protect branches, tags and workflow permissions. Verify the exact commit is present and the entire history is ready for its intended audience. The following command asks for explicit confirmation and publishes a release. It does not change repository visibility.

    python -B release.py publish --revision REVIEWED_COMMIT --out OUT --vault BACKUP.age

6. Verify every draft asset digest before publishing. Check immutable status and re-download from GitHub. Verify all archive hashes, metadata and clean launches. A failed draft stays private. Never edit published assets. If policy activation fails, publish fresh signed approval for the exact immutable bytes. Keep an independent operator copy of the latest signed policy and its sequence. No CI or build identity may change authority.

## Rolling authorization

After migration, updates use immutable signed inventories and release records plus root-signed per-platform approval in updates/Windows.json and updates/Linux.json. Use the renewal command before 30 days elapse and verify its result. The release record itself is valid for at most 90 days. Deliver a higher release before it expires if an upgrade path is required. Expiry blocks updates, not ordinary play. Keep a correct system clock.

    python -B release.py renew --out OUT --vault BACKUP.age --platform Linux

Use the same procedure for Windows. Check the precise signed record and the current policy before issuing any newer approval. Never drop a revoked key. Versioned packages, fingerprints and metadata are project specific.

## Client regression checks

Run the offline tests from the source root with the release dependencies and a C compiler on PATH.

    python -B -m unittest discover -s overquake
    python -B overquake/test_update_client.py

Rebuild the matched game modules, UI, engine and all three renderers. Regenerate the contact texture with overquake/contact_falloff.py if its kernel changes. Check the packed shader and texture and the generated Vulkan shader data. Exclude local measurement builds, recordings, logs, Steam files and imported configurations.

1. Import a fresh settings file with a disposable profile, then select Competitive, Visibility and Custom again. Check active and saved values on restart. Verify the input preferences separately.
2. Compare the same recording on all renderers. Check blast contact, beam styles, item visibility, default weapon and player previews, crosshair and ammo. Repeat in ordinary live play with restricted options set via a config. Demo playback alone cannot verify the live policy.
3. Verify a steady full round, a round end, disconnect and quit. Check that the profile stays untouched during teleport, death and respawn. Compare pre-transition and post-transition input response separately from the snapshot changeover.
4. Keep timings and captures in private QA storage. State whether each test observed command generation, submitted view, compositor output or physical display. Do not infer end-to-end latency from a single interval.

After an intro edit follow overquake/INTRO.md. Check both impact and base tracks, confirm frame count and compare the base track byte for byte. Put the same rebuilt intro PK3 in both platform packages before signing.

## Download check

Check the loose and embedded audio provenance before signing. A nonportable recipe stops packaging. Prepare fresh inputs from the reviewed sources, then rerun the release tests. Never patch a signed archive in place.

Upload one Client archive per operating system for the initial migration. Keep a single SHA256SUMS.txt in the same release. Every digest line is followed by a signature-v2 comment. Never reformat these lines. Download the complete draft to an empty directory and run the matching release.py verify procedure before publication. Compare it with the exact source revision, verify that the repository contains only reviewed public history, and test the extracted clients. Publication and policy changes require explicit owner authorization.

## Independent desktop

Stage the independent Desktop entry point with its own notices, isolated runtime and emblem. Build runtime/commands.json using overquake/build_reference.py. Install overquake/import_cfg.py and the release updater as separate programs. Compare all engine and game module hashes with the approved build. Reject old launcher executables, libraries, resources, caches or source trees. Validate --normal, --pql, --vanilla, --hud, setting persistence, Steam detection and the signed updater before approval.

## Initial release renewal

For the initial release, renew with the verified Client archives and SHA256SUMS.txt in OUT. Run the renewal command once per platform. This increments the signed sequence without authorizing an Update package. After the first subsequent release, use the current version of the tool with its matching Update files. Never run a baseline renewal against a newer authorization.

## Menu, player and headphone checks

Before signing either client, build pak01 from the current content tree. Check its filter, credit and player mask against the versioned sources. Verify HRTF initialization in an isolated profile. Check Classic and Custom at actual size, effect samples, preset changes, role colours and outlines. In a local match switch the own skin between Original and Two-tone and back. Compare the result with the model viewer on all three renderers. Remove test harnesses from staging and verify the shipping module hashes.

## Checks for spectator input and curved walls

Compare first-person next, next, previous with two eligible targets. Check held buttons, team changes, gameplay bindings, menus and replays. On a curved wall compare marks with the same camera and impact coordinates. Check flat faces, inside corners, thin partitions and surfaces marked NOMARKS or NODRAW. Exclude diagnostic modules and test configs from distribution.

## 1.0.2

Ship the local weapon mesh and material preparation scripts together. Never package generated local game content. Publish signed platform policies only after the immutable archives match their digests.

## Cumulative launcher updates

Ship a full installable Update archive for each platform on every stable release.
The launcher chooses the highest stable matching version and downloads only
that payload after checking the signed channel policy. Never require intermediate
archives. Preserve migration support from the first signed client. Manual checks
show progress, including downloaded bytes and verification and installation phases.

## Preflight for 1.0.4

Run test_weapon_clock.py with a C compiler on PATH. Compare Vulkan weapon highlights and check an in-game profile change. Use isolated profiles for editor and import checks. Validate all final signed files and run an upgrade with the previous client before promoting the channel.

Run overquake/test_client_policy.py and overquake/test_import_cfg.py. Check for correct player outline depth, disabled screen damage on a new profile, and intact lamp sprites at high picmip. Verify that the standalone editor license accompanies the desktop. Do not include the private game data used for renderer tests.

Check that all six graphics choices survive a desktop restart and unrelated player edits. Open Create Match and the server browser with the local provider. Check cold and repeated thumbnail lookups.

## Desktop header

Check the desktop header at minimum width, standard width and a wide window, in German and English. Verify the barrel crosses both rows without a seam, the account label is readable, the profile shortcut opens and the server panel covers the muzzle. Confirm the desktop starts if the optional image is absent.

For 1.0.5, compile and run tests/skin_lookup.c with optimizations enabled. Check duplicate names, missing surfaces, model changes and collisions against linear lookup. Build all three renderers. Check filtering and clearing a populated server list, then refresh it.

## Desktop preference checks

In the separate launcher build run test_header.py and test_preferences.py
against a staged runtime with disposable profiles. Check each language and
System, switch languages with a graphics preset and renderer selected, then
reopen the desktop without starting the game. Verify all six presets, fallback
to English, flag placement at minimum width and readable server tooltips.
Keep the private launcher build tree out of the public engine repository.

## Graphics and launcher regression run

Use a disposable profile. Change gamma and a managed effect in game and
restart the launcher. Verify Custom. Select Cinema, Competitive and Custom,
restarting each time. Compare the recovered values. Repeat on each backend.
Import a CRLF CFG, immediately select a preset, then restore Custom twice
with another preset between restores. Verify the import is consumed once and
later edits survive. Compare input settings and bindings. Exercise model,
outline and map previews with local assets. Check missing-asset behaviour.
Repeat a map after an intervening map and compare permanent hunk use.
Check update progress and a signed full install from the previous version
on Windows and Linux, preserving personal files.

## Desktop test to release

Keep isolated Windows test directories off the signed update channel.
Compare the repository README, package README and release notes before
publication. Check that both Workshop links resolve publicly for app 282440.
Remove the pending notice only after verifying the Gibs listing.

Exercise the launcher and game with a global cross, a T override and a PNG
on another weapon. Restore inheritance and restart. Compare odd and even
widths at integer scale and check the packages for legacy reticle assets,
private build paths and local credentials. Repeat on both platforms.

Include the same online play warning and rendering scope in the repository,
client archive and release notes. Link the official Valve FAQ. Never promise
VAC compatibility. Build Windows modules with /PDBALTPATH:%_PDB% and verify
the final qzbin archive rather than intermediate project archives.

## Desktop regression for 1.0.8

Check all five languages, key reassignment, an export and restore with an existing autoexec, the CFG action, HUD edits, both outline colours, model rotation and material fallback. Use a disposable profile. Verify the shipped attribution for the desktop editor and keep the repository URL unchanged. Compare the previous launcher's signed upgrade path on both platforms before promoting the channel.

## Launcher regression checks

Test playing and joining while an update probe is stalled. Cancel before consent and confirm that no installation begins. After consent the updater owns the transaction. Check a weapon with one sensitivity override, another with the same override, then one without it. Saving the active profile must preserve the base sensitivity. Exercise both chat channels and the local character picker.

## Cinema regression checks

Run python overquake/test_cinema.py. Compile shader variants from source before building the clients. Check the Vulkan Cinema and Normal profiles and return to Custom. Verify a manual map greyscale value survives switching presets and restarting the renderer. Compare a legacy map with a modern one in an isolated local profile.

Pan and stop at the same distance from a doorway. Check focus, bloom, solar visibility at occluding edges and reticle colour. Inspect glossy floors around hovering pickups, including screen edges. Check first person lighting, low and medium rocket blood opacity and both sides of the barrel seam. Verify the local model preview with generated materials and with diffuse-only assets.

Check r_oqWeaponMapsActive with the standard and a replacement atlas. Inspect the named profile with the legacy bloom option previously enabled. Ensure the desktop launcher starts the bundled engine with its own profile. Leave existing independent engine installations and their settings untouched.

## Overkill lighting and rocket launcher

Rebuild the scene shader variants and the Vulkan library together. Run the Cinema test suite. In a private Cinema profile, look along the two rows under the twin skylights on Overkill. Pan from both ends, approach the walls and move a light behind an arch. Check that nearby visible lights remain stable while the occluded lights fade. With dynamic lighting enabled and noclip off, compare a fixed sky patch before firing, during muzzle flash, in flight and after impact. The sky should respond to real occlusion.

Regenerate private weapon data from the local stock archive. Inspect both rocket fins in the light while pitching the camera. Repeat with a custom model to check that it remains selected. Keep caches and test profiles outside the packaged client.

## Legacy floor and sunlight checks

Run python overquake/test_relief.py with a C compiler. Compare the metal walkway and stone floor of Campgrounds and the tiled room of Overkill from fixed viewpoints using the Vulkan Cinema profile. Check the shotgun and remaining weapons outdoors on Longest Yard with and without replacement models. Verify cold and warm loads and keep test data outside the release.

## Windows desktop candidate 1.1.0

Keep the unsigned test tree separate from production, release metadata and
installed profiles. Ship the offline cvars.json alongside desktop_editor.py.
Use a clean test profile to verify the guide, portrait grids, server heading
sort direction and numeric latency. Exercise Cinema on Overkill while changing
pitch and firing. On Campgrounds check both sides of the weapons and repeat
hits on a single board. Verify cache rebuild and reuse against local assets.
Exclude all generated imports, user profiles and captures from releases.
Use single-digit patch numbers. Increment the minor when the patch rolls
from 9 to 0. Do not reuse any earlier release identifier.

Run tests/test_client_110.py with Pillow and test_graphics_contract.py.
Check the board atlas and shader in pak01 and the matching game modules.
Keep the independently maintained desktop sources out of the engine repository.

### 1.1.0 local checks

Rebuild the client game and UI module package together. In a local game on
Campgrounds, check match score, player score, match score on successive hits.
No server change or replay endpoint is needed. Test the standalone guide
search, the weapon preview cache, the player gallery and window icons. Recheck
the local weapon preparation cache at model detail -2. Never bundle imported
models, local material caches or player profiles.

### Profile and script checks

Stage the editor and its matching guide together. Keep user snapshots and
launcher-binds.json outside distributed data. With an isolated home, save,
load and delete a named HUD and renderer snapshot. Verify the other
renderers and reticle survive. Exercise a paired alias, a vstr and a chat
binding, then reassign the key manually before disabling the entry. Check
that a cancelled edit keeps its draft. Test the launcher CFG import with
nested files and a graphics override. Compare the resulting active preset
and inspect a new exportuserconfig file before and after a restart.

Run overquake/test_import_cfg.py and verify the desktop invocation uses
--controls-only. Check normal and team chat separately in the input editor.

Test English, German, French, Italian, Spanish and system language selection.
Stage matching editor, guide and update helper versions. Verify translated
header widths, script bindings and profile actions in an isolated home.
Check localized prompts using fixture data without starting a real update.

## Windows desktop regression checks

Run overquake/test_display_modes.py with a C compiler and overquake/test_cinema.py. The display test uses fake driver calls and does not switch the monitor. Check automatic native timing, fractional refresh and rejection of unavailable requests. Keep hardware testing on an appropriate test display separate.

Build the engine and all three renderer DLLs as a matched set. Verify the shader build and exercise Cinema in an isolated profile with locally prepared assets. Inspect a thin roof bar on Campgrounds, the QL shotgun from both sides, rail seams, plasma window and projectile illumination. With 2019 pack 13 mounted verify the console, ammo and beam materials and check for missing image diagnostics. Leave local imports and test profiles outside distribution artifacts.

Open Start Match after Workshop initialization. Check the eight DeFRaG race variants with item 561608148 installed, reload twice, start local games and confirm Race. Verify that other loose files do not gain visibility. Run overquake/test_update_client.py before staging launcher changes.

## 1.1.0 packaging

Compare each platform's engine, three renderer modules and matching qzbin with its release build. Confirm the board atlas is present in pak01 and that no imported game package is shipped. Verify an upgrade with the previous 1.0.10 updater and a profile marker on both platforms.

## 1.1.1

Check all six presets against the desktop table. Verify activation from Competitive and a saved zero-strength profile. Ship one full client archive per platform named PROJECT-vVERSION-PLATFORM-x64.zip (Windows) or PROJECT-vVERSION-PLATFORM-x64.tar.gz (Linux). Never append -Update, even with a shorter display label. Keep the internal Update role and legacy filename recognition. Run test_release.py and test_update_client.py before signing. Verify the installed previous client can select the short filename and reject Dedicated packages. Old launchers that require a suffix need a fresh extraction into a new folder.


## Vulkan sky regression checks

Run overquake/test_sky_order.py with a C11 compiler and
overquake/test_cinema.py. Rebuild the embedded scene vertex shader
with the Vulkan shader toolchain. Verify the embedded bytes against the
compiled module before building the renderer. Use isolated profiles to
compare the same bridge view with and without MSAA, then exercise Cinema
with an occluded sun. Verify actual backend, resolution, camera, depth
format and effect values from the client logs. Count successful Vulkan
presentations after warmup. Exclude input-only iterations, loads,
screenshots and restarts. Keep local map packs and diagnostics out of all
packages. Verify fog, portals and translucent materials before release.

## Competitive client checks

Run overquake/test_competitive_paths.py and the input timing checks with a C11 toolchain.
Check ties and probe data across radix passes, a wrapped snapshot and
a map restart. Use isolated profiles and compare successful presentations
with identical focus, renderer, window, latency mode and cap. Inspect
the present call separately from client work. Keep unsigned candidates
outside the update channel. No dedicated package change is required.

## Vulkan frame slot scheduling

Run overquake/test_competitive_paths.py with a C11 compiler and
the existing input tests. Compare visible Vulkan windows with matching
focus, client extent, present mode, MSAA, cap and latency mode. Exclude
hidden launcher previews. Record successful presentations and separate
fence time before input from waits during drawing. Check capture, resize
and a capped match. Never ship measurement layers or imported game data.

## Frame deadline checks

Run the competitive path tests and native input tests. Check the empty,
pending and rate-limited fragment cases. Verify UDP reception at the
deadline and after a network restart. Exercise 125, 250, 360 and 500 FPS
in visible foreground windows with identical settings. Compare CPU time
and P99 for successful presents separately from isolated timer checks.
Keep external multiplayer sessions free of measurement layers. Exclude
unfocused runs from performance results. No content or protocol change.

## Integrated desktop checks

Run tests/test_console_display.py, overquake/test_video_filename.py,
the client policy checks and the desktop preference, header and HUD tests
against the staged runtime. Exercise all renderer and preset combinations
including readback as Custom. Check new profiles and existing CFG files
separately. Verify that a newer engine selection takes precedence over
an old launcher marker and that a backup CFG cannot select a renderer.

Record and replay a local demo, export a long filename and verify both
audio and video streams. Check name collisions and the AVI fallback.
Do not include local profiles, captures, game data or measurement layers.

## Linux installer alignment

Run overquake/test_installer_version.py together with the offline updater tests. Verify the SHA256SUMS file, a new XDG installation and a second installation using the same files in an isolated Linux guest. Reject mismatched existing files and keep previous desktop versions intact. Test builds carry the unsigned local marker.

## Linux installation verification

Run overquake/test_installer_version.py on Linux. Repeat an installation under a path with spaces. Missing execute permissions and an altered installed inventory must leave the desktop entry untouched. Include cmp and sha256sum in the installer prerequisites.

## Local QL steel checks

Run overquake/test_cinema.py and test_sky_order.py. Rebuild the finish variants with code/renderervk/shaders/compile_finish.py and both Vulkan modules. Compare weapons 1 to 8 offline from a fixed view with a disposable Cinema profile and local stock material cache. Inspect dark rocket vents, the gauntlet, both lightning prongs and bright shotgun and grenade surfaces. Check the specular switch and repeat without prepared maps. Never ship the private weapon archive.

## Local profile and pose qualification

Run overquake/test_legacy_surface.py with a C compiler on PATH, then the Cinema, relief, profile and launcher checks. Package the matching engine, Vulkan library, profile definition and launcher/editor. Rebuild UI and cgame in qzbin for each platform. Compare the unmodified game module byte for byte. Recheck the application checksums, archive modes and external Pure behavior.

Compare six profiles on the same camera, then a second map in Cinema. Use isolated homes and a fresh local cache, repeat with a warmed cache and unprepared assets. Keep all generated weapon and material data outside packages. For a visual fallback set cg_gibTransition 0 before reloading the map. Check stationary and strafing subjects with distinct models, a spectator view, slow playback, teleport, first impact and map restart. Compare physical motion after 96 ms. Confirm that disabled effects do not force another pass. Recheck audio on a real device before release. The numeric stereo fixture does not assess acoustic localization.

For material qualification include the local prepare_ql_weapon_materials.py tool, never its outputs. Rebuild the OQ finish shader variants with compile_finish.py and both Vulkan platform libraries. Verify embedded SPIR-V, the local tool digest and the lm3 cache namespace. Run the synthetic paint, highlight, skin ramp, seam, tiled groove and class checks in test_legacy_surface.py and test_relief.py. Compare classic material switches, the previous generator and the candidate on the same map, camera, profile and model. Confirm weapon changes in the images with noclip off. Check chroma edges, high contrast strips, grazing highlights and unprepared maps. Keep private captures and caches out of distributions.

### Vulkan edge qualification

Run test_cinema.py for both depth conventions and mirrored, collapsed and minified UVs. Rebuild both scene stages and the finish variants using compile_finish.py. Check the embedded shader bytes in both platform modules. Compare an oblique roof opening, a sweep past the screen edge and a dark metal joint from fixed views. Keep clear-depth diagnostics and local gameplay captures outside packages. Use a short frame sample with the same limiter and distinguish capped timing from throughput. No cache migration or replacement game data is needed.

For the aperture regression, run test_cinema.py and capture a fixed view with shafts on and off followed by a camera sweep. Check the penumbra, near silhouettes and flat walls at the early exit. Compare an unshadowed part and the adjacent baked shadow on the same conductor. Check that painted and nonmetallic controls retain their response. Use equal camera commands and verify the captured views before comparing timing or images. Keep test captures out of the client.

### Cinema lighting regression

Rebuild gamma, both scene stages and the prepared world and model variants via compile_finish.py. Check the embedded SPIR-V in both target libraries. Run test_cinema.py, material, graphics and competitive path tests. In isolated profiles compare identical camera positions before and after the change. Include an oblique steel surface, saturated plasma, stone, a character and a sky opening. Inspect for false stripes, colour clipping and near-edge spill. Record short uncapped Vulkan GPU timestamp samples at the same resolution and view. Keep screenshots, cache files and local game data outside all deliverables. A Linux module load check alone cannot certify image quality.

### Vulkan effect regression

Run the Cinema, relief, sky-order and competitive path tests. Recompile the embedded Vulkan shaders and verify the Windows and Linux modules against their SPIR-V. In isolated profiles, capture a grating, a receding floor and a wall at grazing incidence with unchanged optics and maximum shaft, reflection, focus and occlusion strengths. Compare identical views and short GPU timestamps. Check the stationary image for patterns and the near silhouette for light leaks. Keep captures and local material caches outside the packages.

## Desktop wait state verification

Run the independent desktop test_busy.py and test_preferences.py against a staged runtime. Simulate overlapping updater and directory callbacks, a failed launch and clicks queued before unlock. Verify the modal editor and signed installer remain separate and that ordinary controls recover on the next idle cycle. Include the updated desktop entry point and refresh the nested Linux checksum list. Keep tests outside the client.

## 1.1.5 release scope

Verify the launcher version, engine, HUD, Linux installer, both updater policies and Windows resources together. Test the previous updater with a disposable profile. Compare the client archive with the previous file list and verify that the local game cache stays separate.

Check all six named presets and Custom with a fresh profile. Compare the same Campgrounds bridge camera across several headings with individual Cinema effects disabled in turn. Inspect the rocket tube from both sides. Exercise the editor windows, tooltip expiry, profile round trip, console and first-run intro with and without keyboard focus. Verify Windows and Linux upgrades from the previous public clients and confirm the short names in the actual asset list.


Check Vulkan Cinema with r_lodbias -2 and SSR 94 on Campgrounds and Overkill. Check both sides and the first-person view of the stock rocket. Keep the vent backing local, preserving animation and material groups. Verify saved server searches on restart and preserve personal profiles. Keep QL server restrictions and FXAA. Do not import arena-specific weapon effects.

Competitive must request r_picmip 16 and automatic r_oqSoftLightmaps -1 on Vulkan. Confirm on Campgrounds. For remote maps allow only chart-bounded smoothing at effective picmip 6 or higher. Keep black texels, exposure, material restrictions and server limits intact. Check imports with a conflicting texture setting and custom controls.

Check both rocket recesses against the adjacent barrel UVs. Apply Vulkan map chroma correction at final colour upload for cached and ordinary walls, excluding protected textures. Preserve texture alpha and separate model materials.

Check Campgrounds from the bridge at level and upward pitch, then inspect both rocket vents and the first-person weapon on Overkill. Keep weapon effects classic. Do not include OpenVampArena weapon emitters or local game assets.
