# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Vulkan sky ordering code with synthetic draw lists."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SkyOrder(unittest.TestCase):
    def test_world_prefix(self):
        source = (ROOT / "code/renderervk/tr_main.c").read_text()
        start = source.index("static void R_DeferSky(")
        function = source[start:source.index("\n}", start) + 2]
        program = r"""
#include <assert.h>
#include <string.h>
#define ARRAY_LEN(a) (sizeof(a) / sizeof((a)[0]))
enum { PV_NONE, RDF_NOWORLDMODEL, SS_ENVIRONMENT, SS_OPAQUE,
       REFENTITYNUM_WORLD, GLS_DEPTHTEST_DISABLE=8, GLS_DEPTHMASK_TRUE=256 };
typedef struct { int integer; } flag;
static flag flags[5];
static flag *r_fastsky=flags, *r_showsky=flags+1, *r_showtris=flags+2,
            *r_shownormals=flags+3, *r_debugSort=flags+4;
static struct { struct { int portalView; } viewParms; struct { int rdflags; } refdef; } tr;
typedef struct { unsigned stateBits; } stage;
typedef struct {
    int isSky, sort, remappedShader, polygonOffset, numUnfoggedPasses;
    stage *stages[2];
} shader_t;
typedef struct { unsigned sort; int id; } drawSurf_t;
static stage solid = {GLS_DEPTHMASK_TRUE}, cloud = {0};
static shader_t sky = {1,SS_ENVIRONMENT,0,0,1,{&cloud}};
static shader_t wall = {0,SS_OPAQUE,0,0,1,{&solid}};
static void R_DecomposeSort(unsigned key,int *entity,shader_t **shader,int *fog,int *light) {
    *entity = key == 3 ? 0 : REFENTITYNUM_WORLD;
    *shader = key == 1 ? &sky : &wall;
    *fog = key == 4;
    *light = 0;
}
""" + function + r"""
static void unchanged(void) {
    drawSurf_t a[] = {{1,1},{2,2}};
    R_DeferSky(a,2);
    assert(a[0].id==1 && a[1].id==2);
}
int main(void) {
    for (unsigned stop=3; stop<=4; ++stop) {
        drawSurf_t a[]={{1,1},{1,2},{2,3},{2,4},{2,5},{stop,6},{2,7}};
        int expected[]={3,4,5,1,2,6,7};
        R_DeferSky(a,7);
        for (int i=0;i<7;++i) assert(a[i].id==expected[i]);
    }
    for (int i=0;i<5;i++) {
        flags[i].integer=1; unchanged(); flags[i].integer=0;
    }
    tr.viewParms.portalView=1; unchanged(); tr.viewParms.portalView=0;
    tr.refdef.rdflags=RDF_NOWORLDMODEL; unchanged(); tr.refdef.rdflags=0;
    cloud.stateBits=GLS_DEPTHTEST_DISABLE; unchanged(); cloud.stateBits=0;
    wall.remappedShader=1; unchanged(); wall.remappedShader=0;
    wall.polygonOffset=1; unchanged(); wall.polygonOffset=0;
    wall.numUnfoggedPasses=2; unchanged(); wall.numUnfoggedPasses=1;
    solid.stateBits|=1; unchanged(); solid.stateBits=GLS_DEPTHMASK_TRUE;
    drawSurf_t many[66];
    for (int i=0;i<66;++i) { many[i].sort=i<65?1:2; many[i].id=i; }
    R_DeferSky(many,66);
    for (int i=0;i<66;++i) assert(many[i].id==i);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "sky.c").write_text(program)
            compiler = (["cl", "/nologo", "/std:c11", "sky.c"] if shutil.which("cl")
                        else ["cc", "-std=c11", "sky.c", "-o", "sky"])
            subprocess.run(compiler, cwd=work, check=True)
            subprocess.run([work / ("sky.exe" if (work / "sky.exe").exists() else "sky")],
                           cwd=work, check=True)


if __name__ == "__main__":
    unittest.main()
