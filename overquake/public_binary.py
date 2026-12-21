# SPDX-License-Identifier: GPL-2.0-or-later
"""Normalize only compiler source locations and CodeView filenames in unsigned PE builds."""
from pathlib import PureWindowsPath
import re
import struct

_PATH = re.compile(rb"(?i)[a-z]:[\\/](?:users|build|work|workspace|src|projects)[\\/][^\0\r\n]{1,1023}\0")


def normalize(data):
    if not data.startswith(b"MZ") or not _PATH.search(data):
        return data
    pe = struct.unpack_from("<I", data, 60)[0]
    if data[pe:pe+4] != b"PE\0\0":
        raise ValueError("Invalid PE header")
    count, opt_size = struct.unpack_from("<H12xH", data, pe + 6)
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    cert = opt + {267: 96, 523: 112}[magic] + 32
    if any(struct.unpack_from("<II", data, cert)):
        raise ValueError("Replace signed binary with a clean upstream build")
    sections = []
    for i in range(count):
        pos = opt + opt_size + 40*i
        if data[pos:pos+8].rstrip(b"\0") == b".rdata":
            size, offset = struct.unpack_from("<II", data, pos + 16)
            sections.append((offset, offset+size))
    out = bytearray(data)
    for match in _PATH.finditer(data):
        start, end = match.span()
        path = PureWindowsPath(match[0][:-1].decode("ascii"))
        if (not any(a <= start and end <= b for a,b in sections)
                or path.suffix.lower() not in (".c", ".cpp", ".h", ".hpp", ".pdb")
                or path.suffix.lower() == ".pdb" and data[start-24:start-20] != b"RSDS"
                or path.suffix.lower() != ".pdb" and data[start-1] != 0):
            raise ValueError("Rebuild with relative diagnostic paths")
        out[start:end] = path.name.encode("ascii").ljust(end-start, b"\0")
    if any(data[opt+64:opt+68]):
        import ctypes
        if not hasattr(ctypes, "WinDLL"):
            raise ValueError("Use a Windows build host to update the image checksum")
        checksum = ctypes.WinDLL("imagehlp", winmode=0x800).CheckSumMappedFile
        checksum.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                             ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
        checksum.restype = ctypes.c_void_p
        before, after = ctypes.c_uint32(), ctypes.c_uint32()
        view = (ctypes.c_ubyte * len(out)).from_buffer(out)
        if not checksum(view, len(out), ctypes.byref(before), ctypes.byref(after)):
            raise ValueError("Could not refresh PE checksum")
        struct.pack_into("<I", out, opt+64, after.value)
    return bytes(out)

