# OverQuake development rules

Read ARCHITECTURE.md and RELEASE-OPERATIONS.md before development. Check the affected module, packaging rules and existing tests. Update those documents and regression tests with each change to behaviour or dependencies. Fundamental architecture changes require explicit prior approval by the project owner.

Preserve input timing, frame pacing, prediction, compatibility, renderer selection and personal profiles. Use isolated test profiles. Never bundle locally imported game content. Preserve source, license and attribution for every component. Unclear rights block delivery.

Keep private infrastructure strictly separate. Never commit private endpoints, host configuration, operator names, credentials, remote access details, internal paths, logs, personal data or local deployment procedures. Review the entire proposed history, generated files, binaries and nested archives before release. Investigate and rotate any exposed credentials privately. Obtain owner approval before altering history.

Build jobs may prepare unsigned artifacts only. Test with disposable keys and isolated metadata. The owner alone authorizes official signatures, releases and production delivery. Never move a released tag or overwrite a published artifact.

## Independent desktop

Do not introduce launcher source, assets or third-party code from the former launcher into the distribution. Treat the desktop, GPL engine and GPL utilities as independent programs. Review LAUNCHER.md before changing any interface and keep its compatibility tests current.

## Client archive names

Ship one full client archive per platform named PROJECT-vVERSION-PLATFORM-x64.zip (Windows) or PROJECT-vVERSION-PLATFORM-x64.tar.gz (Linux). Never append -Update, even with a shorter display label. Keep the internal Update role and legacy filename recognition. Run test_release.py and test_update_client.py before signing.

Before delivery, test the first start, key input, tooltip expiry and modal windows in isolated profiles. Block input only during actual work. Keep the game HUD free of version labels, including when an older profile sets cg_drawVersion. Retain version diagnostics in the console. Vulkan Cinema uses FXAA without MSAA. Check ambient occlusion, reflections, depth of field and the sun at several angles. Require final owner approval after QA before public delivery.


Check Vulkan Cinema with r_lodbias -2 and SSR 94 on Campgrounds and Overkill. Check both sides and the first-person view of the stock rocket. Keep the vent backing local, preserving animation and material groups. Verify saved server searches on restart and preserve personal profiles. Keep QL server restrictions and FXAA. Do not import arena-specific weapon effects.

Competitive must request r_picmip 16 and automatic r_oqSoftLightmaps -1 on Vulkan. Confirm on Campgrounds. For remote maps allow only chart-bounded smoothing at effective picmip 6 or higher. Keep black texels, exposure, material restrictions and server limits intact. Check imports with a conflicting texture setting and custom controls.

Check both rocket recesses against the adjacent barrel UVs. Apply Vulkan map chroma correction at final colour upload for cached and ordinary walls, excluding protected textures. Preserve texture alpha and separate model materials.

Verify Campgrounds roof pitch changes in motion and both sides of the local rocket vent. Keep detached sky glare out of the diffuse fallback. Keep weapon effects classic. Do not include OpenVampArena weapon emitters or local game assets.
