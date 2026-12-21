# Asset sources and licensing

All selected third-party art below is explicitly published as **CC0 / Public Domain** on its source page.

## Primary 3D gib source

**3D dungeon debris - gibs** — Paul Wortmann, OpenGameArt  
Source page: https://opengameart.org/content/3d-dungeon-debris-gibs  
Direct archive: https://opengameart.org/sites/default/files/gibs_1.zip  
License: CC0  
Contents stated by the author: Blender source plus OBJ exports of each piece; heart, lungs, arm/leg/hand/gore debris and textures.  
Use in OVA: convert individual OBJ pieces to one-frame MD3 models.

## Blood wall/floor/ceiling decals

**Blood splat** — TobiasM, OpenGameArt  
Source page: https://opengameart.org/content/blood-splat  
Direct file: https://opengameart.org/sites/default/files/blood_splat.png  
License: CC0  
Use: large irregular blood decal, random rotation/scale.

**miscBloodDecalParticles – blood_splatter_01_base.png** — OpenGameArt  
Source page: https://opengameart.org/content/miscblooddecalparticles-bloodsplatter01basepng  
Direct file: https://opengameart.org/sites/default/files/oga-textures/77840/blood_splatter_01_base.png  
License: CC0  
Use: secondary decal variant.

**miscBloodDecalParticles – blood_drops_01.png** — OpenGameArt  
Source page: https://opengameart.org/content/miscblooddecalparticles-blooddrops01png  
Direct file: https://opengameart.org/sites/default/files/oga-textures/77840/blood_drops_01.png  
License: CC0  
Use: smaller droplets / floor and wall detail.

## Airborne particle texture

**miscBloodDecalParticles – blood_particle_01.png** — OpenGameArt  
Source page: https://opengameart.org/content/miscblooddecalparticles-bloodparticle01png  
Direct file: https://opengameart.org/sites/default/files/oga-textures/77840/blood_particle_01.png  
License: CC0  
Use: short-lived airborne blood particle only; not a round-persistent decal.

## Optional sprite reference

**Bloodspatter and Gibs** — Ragnar Random, OpenGameArt  
Source page: https://opengameart.org/content/bloodspatter-and-gibs  
Direct file: https://opengameart.org/sites/default/files/bloodsplatterandgibs.png  
License: CC0  
Use: optional visual reference / particle source, not required for the core MD3 pipeline.

## License policy for OVA

Do not substitute assets whose license cannot be verified.  
Do not use Quake Live proprietary gib/texture content in the public package.  
Do not silently copy original Quake 3 retail art into the public package.

The acquisition script fails loudly if a selected source cannot be downloaded.

## Project verification / import scope (2026-10-04)

The five required source pages were checked directly and list CC0. Exact acquired
file hashes are pinned in SOURCE_MANIFEST.json; see LICENSE_VERIFICATION.json.
The optional sprite reference above was not acquired and is not in output.
The gib author credits Scribe / Daniel Stephens for the heart/lungs, Katsukagi's
Organic Matter 001 for modified textures, and MakeHuman for the human source.
Original credits.txt is preserved as UPSTREAM_CREDITS.txt.

Generated candidates retain a per-file source ID/URL, author, CC0 license,
source archive/download hash, source member hash and output hash. Model transforms
and explicit shared-atlas resolution are documented in MODEL_SELECTION.json.
No public runtime import has been performed. CC0 statements here refer to the
listed art; no license for user-provided preparation code is inferred.
