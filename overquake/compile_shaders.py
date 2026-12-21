# SPDX-License-Identifier: GPL-2.0-or-later
"""Recompile the OQ shader variants with a supplied Khronos glslang binary."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glslang", type=Path)
    compiler = parser.parse_args().glslang.resolve(strict=True)
    shaders = Path(__file__).resolve().parents[1] / "code/renderervk/shaders"
    generated = shaders / "spirv/shader_data.c"
    source = generated.read_text(encoding="ascii")
    tasks = [("gamma_frag_spv", "gamma.frag", [])]
    for name, defines in (("", []), ("_fog", ["USE_FOG"]),
                          ("_line", ["USE_LINE"]), ("_line_fog", ["USE_LINE", "USE_FOG"])):
        tasks.append(("frag_light" + name, "light_frag.tmpl", defines))
    with tempfile.TemporaryDirectory(prefix="oq-shader-") as scratch:
        binary = Path(scratch) / "shader.spv"
        for name, shader, defines in tasks:
            subprocess.run([str(compiler), "-V", "-S", "frag", "-o", str(binary),
                            *["-D" + define for define in defines], str(shaders / shader)],
                           check=True)
            data = binary.read_bytes()
            lines = [", ".join(f"0x{byte:02X}" for byte in data[i:i + 16])
                     for i in range(0, len(data), 16)]
            block = f"const unsigned char {name}[{len(data)}] = {{\n\t"
            block += ",\n\t".join(lines) + "\n};"
            source, replaced = re.subn(rf"const unsigned char {name}\[\d+\] = \{{.*?\n\}};",
                                       lambda _: block, source, flags=re.S)
            if replaced != 1:
                raise ValueError(f"Missing or duplicate shader array {name}")
    generated.write_text(source, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
