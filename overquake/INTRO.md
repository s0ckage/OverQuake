# Rebuilding the OverQuake intro

The engine draws the runner at playback time. It uses the local Steam App 282440 installation for the original Doom default skin, player animation, rocket launcher, boot sounds and taunt. The multiplayer profile is independent. Missing local model files leave the logo sequence playable. Keep Steam files, captures of the runner and generated player caches out of the release.

The two video tracks contain only the OverQuake scene, with a separate impact sequence for clients that enable gore. The base track includes synthesized stereo thunder. The engine draws the black background directly until frame 66. The strike at frame 69 reveals the logo and title together. Source files for the emblem and lettering are in strike_shapes.py.

## Build

Run these commands from the source root. The reference render uses Blender 3.6.23 with Cycles and OptiX. The packaging script requires Python 3, NumPy and Pillow. Use a working copy of the built baseqz/pak01.pk3 as the input package. The client reads the 32-frame OVA meshes directly for all animation phases, including the transition from a ceiling to free fall. The older support meshes are optional.

```sh
blender -b --factory-startup -P overquake/strike.py -- render-output banner
blender -b --factory-startup -P overquake/strike.py -- overquake icon
blender -b --factory-startup -P overquake/strike.py -- frames 66 119
blender -b --factory-startup -P overquake/strike.py -- impact impact pak01.pk3
python overquake/strike_pack.py frames impact
```

The intro and executable icons share the tapered ring and lightning tail. The independent [desktop front end](../LAUNCHER.md) uses the project emblem. Place overquake/z_oq_intro.pk3 next to qzbin.pk3 and pak01.pk3 in baseqz on both platforms. Keep the credits in licenses/ova_gore inside pak01.pk3.

To rebuild just the impact track, render the impact directory with the current
pak01.pk3, then run the following command from the repository root.

```sh
python overquake/strike_pack.py --impact-only original/z_oq_intro.pk3 impact rebuilt/z_oq_intro.pk3
```

The destination directory must exist. The tool creates a new archive, verifies
all 114 frames and copies the base track including its stereo mix unchanged.
Set OQ_CYCLES_CPU=1 to reserve the GPU for other applications during rendering.

The final frame checks all left-side bodies for rest and validates the lowest rotated vertex against the contact plane. Keep the shallow depth correction after the trajectories have been solved so it cannot change the timing of the impact or the random sequence. Inspect frames 100, 130 and 182 at full resolution.
