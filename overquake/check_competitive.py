#!/usr/bin/env python3
"""Exercise the production arithmetic without game data. Pass a C compiler as arguments."""
from pathlib import Path
import subprocess
import sys
import tempfile


def body(source, signature):
    text = (root / source).read_text(encoding="latin1")
    start = text.index(signature)
    return text[start:text.index("\n}", start) + 2]


root = Path(__file__).resolve().parents[1]
src = '''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef int qboolean;
struct {
    float viewangles[3];
    struct { double remainder; float last; } mouseAngle[2];
} cl;
''' + body("code/client/cl_input.c", "static void CL_AddMouseAngle(") + '''
static void angles(void) {
    const int fps[] = {125,144,165,240,250,360,500,1000,1753};
    const float yaw = .022f;
    for (int j = 0; j < 9; ++j) {
        for (int axis = 0; axis < 2; ++axis) {
            const float start = axis ? 7373.0f : 17.0f;
            cl.viewangles[axis] = start;
            int prev = 0;
            for (int i = 1; i <= 2*fps[j]; ++i) {
                int counts = i * 2000 / fps[j];
                CL_AddMouseAngle(axis, -(double)yaw * (counts - prev));
                prev = counts;
            }
            assert(cl.viewangles[axis] == (float)(start - 4000.0 * yaw));
            cl.viewangles[axis] = 10;
            CL_AddMouseAngle(axis, -(double)yaw);
            assert(cl.viewangles[axis] == (float)(10.0 - yaw));
        }
    }
}
'''
src += '''
static int64_t com_frameTargetUs;
static int com_framePhase, com_frameTargetFps;
''' + body("code/qcommon/common.c", "static int64_t Com_NextFrameTarget(") + '''
static void deadlines(void) {
    int64_t now = 1;
    const int fps[] = {125,144,165,240,250,360,500,1000};
    for (int i = 0; i < 8; ++i) {
        int rate = fps[i], period = 1000000 / rate;
        int64_t start = now;
        for (int n = 1; n <= rate * 3600; ++n) {
            now = Com_NextFrameTarget(now, rate, period, 1);
            assert(now - start == n * 1000000LL / rate);
        }
        now += 50000;
        assert(Com_NextFrameTarget(now, rate, period, 1) == now);
    }
}
'''
src += 'int main(void) { angles(); deadlines(); puts("PASS"); return 0; }'
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "check.c"
    exe = path.with_suffix(".exe")
    path.write_text(src, encoding="latin1")
    cc = sys.argv[1:] or ["cc"]
    subprocess.run([*cc, "-std=c11", "-O2", "-UNDEBUG", str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
