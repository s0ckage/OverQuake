# SPDX-License-Identifier: GPL-2.0-or-later
"""Build-only layout rules for verified inputs. The bridge is never a normal install."""
from pathlib import PurePosixPath
from hashlib import sha256
from io import BytesIO
import tarfile
import zipfile
import json

MANIFEST = "runtime/client-files.json"
OLD_MANIFEST = "docs/client-files.json"


def destination(name, dedicated=False):
    """Map a previously verified staging path to its final package path."""
    if name in (OLD_MANIFEST, "INSTALL-MANIFEST.json", "docs/BUILD-INFO.json", "BUILD-INFO.json",
                "docs/ASSET-PROVENANCE.json", "ASSET-PROVENANCE.json", "SHA256SUMS.txt",
                "tools/ova/configure_linux_fleet.py", "tools/ova/LINUX-FLEET.md",
                "RELEASE.md", "CHANGELOG.md"):
        return None
    if name in ("docs/THIRD-PARTY.md", "THIRD-PARTY.md", "COPYING.txt"):
        return "LICENSES/" + PurePosixPath(name).name
    if name.startswith("docs/"):
        if not name.endswith(".md"):
            raise ValueError("Unknown staging document " + name)
        return None
    if name in ("update_client.py", "tools/update_client.py"):
        return "runtime/update_client.py"
    if dedicated and "/" not in name and name.endswith((".exe", ".x64", ".dll")):
        return "bin/" + name
    for old, new in (("bin/local-assets/", "runtime/local-assets/"),
                     ("bin/launcher-assets/", "runtime/launcher/assets/"),
                     ("launcher-assets/", "runtime/launcher/assets/"),
                     ("tools/ova/", "runtime/"), ("tools/", "runtime/")):
        if name.startswith(old):
            return new + name[len(old):]
    return name


def payload_manifest(files, project, platform, version):
    """Return the precise signed record. For Linux OverQuake use app-relative paths."""
    if not files or any(name in files for name in (OLD_MANIFEST, MANIFEST)):
        raise ValueError("Expected a complete unsigned staging tree")
    return dict(project=project, platform=platform, version=list(version),
                files={name: sha256(data).hexdigest() for name, (data, _) in files.items()})


def bridge(files, project, platform, version, sign):
    """Add the legacy envelope to a fully signed clean client in a separate mapping."""
    if MANIFEST not in files or OLD_MANIFEST in files:
        raise ValueError("Expected signed client files")
    old = dict(files)
    ova = project == "OpenVampArena"
    old["update_client.py" if ova else "tools/update_client.py"] = files["runtime/update_client.py"]
    if ova:
        old["openvamparena/openvamparena.pk3"] = old.pop("openvamparena/ova10.pk3")
        old["openvamparena/pak_ova_gamecode.pk3"] = old.pop("openvamparena/ova11.pk3")
        if platform == "Windows":
            for name, item in files.items():
                if name.startswith("runtime/python/"):
                    old["tools/ova/python/" + name[len("runtime/python/"):]] = item
    record = dict(project=project, platform=platform, version=list(version),
                  files={n: sha256(b).hexdigest() for n, (b, _) in old.items()})
    old[OLD_MANIFEST] = sign(record), 0o644
    return old


def archive(files, stream, windows):
    """Write normalized metadata, UTF-8 names and no host attributes or timestamps."""
    seen = set()
    def entries():
        for name, (data, mode) in sorted(files.items()):
            path = PurePosixPath(name)
            if (not path.parts or path.is_absolute() or ".." in path.parts or str(path) != name
                    or "\\" in name or ":" in name or name.casefold() in seen):
                raise ValueError("Unsafe or duplicate staged file " + name)
            seen.add(name.casefold())
            yield name, data, 0o755 if mode & 0o111 else 0o644
    if windows:
        with zipfile.ZipFile(stream, "w") as z:
            for name, data, mode in entries():
                entry = zipfile.ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (0o100000 | mode) << 16
                z.writestr(entry, data, compress_type=zipfile.ZIP_STORED if name.endswith(".pk3")
                           else zipfile.ZIP_DEFLATED, compresslevel=3)
    else:
        import gzip
        with gzip.GzipFile(fileobj=stream, filename="", mode="wb", compresslevel=1, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w|") as tar:
                for name, data, mode in entries():
                    entry = tarfile.TarInfo(name)
                    entry.size, entry.mode = len(data), mode
                    tar.addfile(entry, BytesIO(data))

