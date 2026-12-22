# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile the real cosmetic clock and compare equal time across render rates."""
import shutil
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent / "../code/cgame"
view = (root/'cg_view.c').read_text(encoding="utf8")
start = view.index("static void CG_UpdateGunClock(")
clock = view[start:view.index("\n}", start) + 2]
program = """
#include <math.h>
#include <assert.h>
#define M_PI_TEST 3.141592653589793
#ifndef M_PI
#define M_PI M_PI_TEST
#endif
enum { EF_TELEPORT_BIT=4, ANIM_TOGGLEBIT=128, LEGS_WALK=1,
       LEGS_BACKWALK=2, PERS_SPAWN_COUNT=0, ENTITYNUM_NONE=1023, PMF_DUCKED=1 };
typedef struct { int eFlags, legsAnim, clientNum, persistant[1], bobCycle,
                     groundEntityNum, pm_flags; } playerState_t;
static struct { int time, gunClockValid, gunClock, gunClient, gunSpawn,
                    gunTeleport, gunPhase; float xyspeed,gunSwing; } cg;
""" + clock + """
int main(void) {
    const int fps[] = {30, 60, 125, 144, 250, 333, 500, 1000, 2000, 4000};
    for (int idx=0; idx<10; ++idx) for(int rate=2;rate<=4;++rate) {
        playerState_t state={0};
        state.legsAnim = rate==2 ? LEGS_WALK : 0;
        state.pm_flags = rate==4 ? PMF_DUCKED : 0;
        cg.gunClockValid=0;
        cg.xyspeed=250;
        for (int i=0;i<=fps[idx]*10;++i) {
            cg.time=(i*1000)/fps[idx];
            CG_UpdateGunClock(&state);
            CG_UpdateGunClock(&state);
            assert(cg.gunPhase==((cg.time*rate)&2047));
            if(cg.time%8==0) {
                int ql=(cg.time/8*rate)&255;
                assert(fabs(cg.gunSwing-sin((ql&127)*M_PI/127.))<0.00001);
                assert((cg.gunPhase>>10)==(ql>>7));
            }
        }
        int hold = cg.gunPhase;
        cg.time+=8; state.groundEntityNum=ENTITYNUM_NONE;
        CG_UpdateGunClock(&state); assert(cg.gunPhase==hold);
        state.eFlags=EF_TELEPORT_BIT; CG_UpdateGunClock(&state); assert(!cg.gunPhase);
        state.groundEntityNum=0; cg.time+=8;
        CG_UpdateGunClock(&state); assert(cg.gunPhase==8*rate);
        cg.xyspeed=0; CG_UpdateGunClock(&state); assert(!cg.gunPhase);
    }
    return 0;
}
"""
compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("cl")
if not compiler:
    raise SystemExit("Run with a C compiler on PATH")
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    (tmp / 'clock.c').write_text(program, encoding="utf8")
    flags = ['/nologo','/std:c11','clock.c'] if Path(compiler).stem.lower()=='cl' else [
        '-std=c11','clock.c','-o','clock.exe','-lm']
    subprocess.run([compiler,*flags],cwd=tmp,check=True)
    subprocess.run([str(tmp/'clock.exe')],cwd=tmp,check=True)
    print("PASS gun clock 30-4000 fps, reference 8 ms")
