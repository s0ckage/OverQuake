# OVERQUAKE V2, Windows x64

> Historical build notes. Current clients build the effects from content/pak01. Omit the legacy standalone effects archive.

This snapshot starts from the supplied OVERQUAKE Classic MenuFix f54820b source with Quake Zero fdc22bf. The full input distribution and the OVA source are in the parent workspace. See COPYING.txt for the engine license and the notices inside z_oq_gore.pk3 for the imported effects.

Use an x64 Visual Studio 2022 developer shell with v143, Python 3, the Python Launcher and the dependencies from the original source archive. The local build used the original SDL3 library and headers. Generate the SDL3 import library from the included SDL3 project if code/libs/win64/SDL3.lib is missing. Keep the runtime matching your SDL build. From the extracted source directory run the following PowerShell commands.

    foreach ($project in 'libjpeg-turbo','libogg','libvorbis','libvorbisfile','quakezero','vulkan','opengl1','opengl2','cgame') {
        msbuild "misc/msvc/$project.vcxproj" /m:5 /p:Configuration=Release /p:Platform=x64 /p:PlatformToolset=v143
        if ($LASTEXITCODE) { throw $project }
    }

The desktop front end is distributed separately. See [LAUNCHER.md](../LAUNCHER.md).

The generated SPIR-V is included. After editing shaders, run both overquake/compile_scene.py and overquake/compile_shaders.py with the path to glslang.exe as the sole argument before building Vulkan.

Use the supplied Windows package as the runtime layout. The launcher goes at its root. From build/Release/x64 copy quakezero.x86_64.exe, opengl1x86_64.dll, opengl2x86_64.dll and vulkanx86_64.dll to engines/quakezero. Replace only cgamex86_64.dll inside the original baseqz/qzbin.pk3 with the new build from build/Release/x64/baseqz. Keep qagame, UI, SDL, the original license files, the importer, its Python runtime and z_oq_gore.pk3. No server logic or network protocol changes are needed.

To generate private weapon data using a local Steam installation, install Pillow and the image-processing dependencies of the included weapon tools. Run the following with your own paths.

    python overquake/weapons/prepare.py "PATH_TO_QUAKE_LIVE" "PATH_TO_OQ/profiles/quakezero/baseqz" --cache "PATH_TO_LOCAL_CACHE"

The locally derived weapon package, profiles and original Steam App 282440 content must stay private. MP4 segment export uses FFmpeg from the game directory or the system PATH when available. The Windows encoder is the fallback.
