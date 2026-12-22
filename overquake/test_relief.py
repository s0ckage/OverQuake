# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile the Vulkan texture registration functions with synthetic inputs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Relief(unittest.TestCase):
    def test_tile_and_grain(self):
        cc = shutil.which("cl") or shutil.which("cc")
        if not cc:
            self.skipTest("needs a C compiler")
        root = next(p for p in Path(__file__).resolve().parents if (p / "code/renderervk").is_dir())
        source = (root / "code/renderervk/tr_image.c").read_text()
        def function(name):
            i = source.index(name)
            return source[i:source.index("\n}", i)+2]
        functions = [function(n) for n in ("static void R_FilterFloorGrain(",
                     "static int R_ReliefTap(", "static void R_ReliefFilter(", "static void R_BakeRelief(")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"test.c").write_text(PREAMBLE + "\n\n".join(functions) + TEST)
            command = ([cc, "/nologo", "/std:c11", "test.c", "/Fe:test.exe"]
                       if Path(cc).stem.lower() == "cl" else [cc, "-std=c11", "test.c", "-lm", "-o", "test.exe"])
            subprocess.run(command, cwd=path, check=True)
            subprocess.run([str(path / "test.exe")], cwd=path, check=True)


PREAMBLE = r"""
#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char byte;
#define Q_stristr strstr
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
static struct { void *(*Malloc)(size_t); void (*Free)(void*); } ri = { malloc, free };
"""

TEST = r"""
int main(void) {
    enum { W=32, N=W*W };
    byte y[N], diffuse[4*N], copy[4*N];
    byte *maps=malloc(8*N);
    int i;
    for (i=0; i<N; ++i) {
        y[i]=((i+i/W)&1)?210:50;
        memset(diffuse+4*i,y[i],3);
        diffuse[4*i+3]=255;
    }
    R_BakeRelief(maps,y,W,W,0,1);
    for (i=0; i<N; ++i)
        assert(maps[4*i]==128 && maps[4*i+1]==128 && maps[4*i+2]==255);
    for (i=0; i<N; ++i) y[i]=i%W ? 170 : 25;
    R_BakeRelief(maps,y,W,W,0,0);
    assert(maps[4]<124 && maps[4*(W-1)]>132);
    assert(abs(maps[4]+maps[4*(W-1)]-256)<=1);
    for (i=0; i<N; ++i) {
        assert(maps[4*i+1]==128 && maps[4*i+2]>=249);
        assert(!memcmp(maps+4*(i%W),maps+4*i,4));
    }
    memcpy(copy,diffuse,sizeof(copy));
    R_FilterFloorGrain("textures/stone_floor/tile.jpg",diffuse,W,W);
    assert(!memcmp(copy,diffuse,sizeof(copy)));
    diffuse[3]=0;
    R_FilterFloorGrain("textures/base_floor/metal.jpg",diffuse,W,W);
    diffuse[3]=255;
    assert(!memcmp(copy,diffuse,sizeof(copy)));
    R_FilterFloorGrain("textures/base_floor/metal.jpg",diffuse,W,W);
    assert(diffuse[0]>90 && diffuse[4]<170 && diffuse[3]==255);
    free(maps);
    return 0;
}
"""

if __name__ == "__main__":
    unittest.main()
