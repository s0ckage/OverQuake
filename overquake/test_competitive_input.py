# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual input and packet clocks without a server or game assets."""
import shutil
import subprocess
import tempfile
from pathlib import Path

source = (Path(__file__).resolve().parents[1] / "code/client/cl_input.c").read_text()


def function(signature):
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


program = """
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef int qboolean;
struct {
    float viewangles[2];
    struct { double remainder; float last; } mouseAngle[2];
} cl;
static int64_t oqSendDue, oqSendEarliest;
static int oqSendPhase;
""" + function("static void CL_AddMouseAngle(") + "\n" + function("static void CL_AdvanceSendClock(") + """
int main(void) {
    const int fps[] = {125,144,165,200,240,250,360,500,1000,1753};
    for(int j=0;j<10;j++) {
        int n=0, prev=0, rate=fps[j];
        int64_t last=0;
        oqSendDue=oqSendEarliest=0;
        cl.viewangles[0]=7373.f;
        for(int i=0;i<rate*10;i++) {
            int counts=(i+1)*2000/rate;
            int64_t now=1000000+1000000LL*i/rate+(i*143)%201-100;
            CL_AddMouseAngle(0,-(double).022f*(counts-prev));
            prev=counts;
            if(now+250 < oqSendDue || now+250 < oqSendEarliest)continue;
            assert(now-last>=5750);
            last=now;
            CL_AdvanceSendClock(now,125,1);
            ++n;
        }
        assert(cl.viewangles[0]==(float)(7373.-20000.*.022f));
        assert(n<=1251);
        if(rate==144 || rate==165 || rate==250 || rate==500)assert(n==1250);
        CL_AdvanceSendClock(last+200000,125,1);
        assert(oqSendDue==last+208000);
    }
    for(int hz=15;hz<=125;hz++) {
        CL_AdvanceSendClock(1000000,hz,0);
        for(int i=1;i<hz;i++)CL_AdvanceSendClock(oqSendDue,hz,1);
        assert(oqSendDue==2000000);
    }
    puts("PASS angular carry, send spacing, fractional rates and stall recovery");
}
"""
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    (work / "input.c").write_text(program)
    cmd = (["cl","/nologo","/std:c11","input.c"] if shutil.which("cl")
           else ["cc","-std=c11","input.c","-o","input"])
    subprocess.run(cmd, cwd=work, check=True)
    subprocess.run([work / ("input.exe" if (work/"input.exe").exists() else "input")], cwd=work, check=True)

