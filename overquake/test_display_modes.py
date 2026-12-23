# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the production fullscreen code against a fake display, without opening windows."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = shutil.which("cl") or shutil.which("cc") or shutil.which("clang")

FAKE = r"""
#include <assert.h>
#include <stddef.h>
#include <string.h>
typedef int qboolean;
enum { qfalse, qtrue };
#include <stdbool.h>
#ifndef _WIN32
#define _WIN32 1
#endif
typedef int SDL_DisplayID;
typedef struct { int w, h; float refresh_rate; } SDL_DisplayMode;
static SDL_DisplayMode fakeDesktop = {2560,1440,239.96f}, closest = {2560,1440,144};
static struct { int vidWidth, vidHeight, displayFrequency; } glConfig = {2560,1440,0};
static int hz, switches, queries, fullscreenOn, failed;
static int getHz(const char *key) { return hz; }
static void logText(int level, const char *fmt, ...) {}
static struct {int (*Cvar_VariableIntegerValue)(const char*); void (*Printf)(int,const char*,...);} ri = {getHz,logText};
enum { PRINT_ALL, PRINT_DEVELOPER };
#define SDL_GetDisplayForWindow(w) 1
#define SDL_GetPrimaryDisplay() 1
#define SDL_GetDesktopDisplayMode(d) (&fakeDesktop)
#define SDL_GetClosestFullscreenDisplayMode(d,w,h,r,b,m) (++queries, *(m)=closest, 1)
#define SDL_SetWindowFullscreenMode(w,m) (switches += ((m)!=NULL), !failed)
#define SDL_SetWindowFullscreen(w,on) (fullscreenOn=(on), 1)
#define SDL_SyncWindow(w)
#define SDL_GetError() ""
"""

CHECKS = r"""
int main(void) {
    assert(GLimp_ApplyFullscreen(1) && fullscreenOn && glConfig.displayFrequency == 240);
    hz = 240;
    assert(GLimp_ApplyFullscreen(1) && queries == 0 && switches == 0);
    hz = 144;
    assert(GLimp_ApplyFullscreen(2) && switches == 0 && queries == 0);
    assert(GLimp_ApplyFullscreen(1) && switches == 1 && glConfig.displayFrequency == 144);
    hz = 360;
    assert(!GLimp_ApplyFullscreen(1) && switches == 1);
    hz = 0;
    glConfig.vidWidth = 1920;
    assert(!GLimp_ApplyFullscreen(1) && switches == 1);
    closest.w = 1920;
    assert(GLimp_ApplyFullscreen(1) && switches == 2);
    assert(GLimp_ApplyFullscreen(0) && !fullscreenOn);
    failed = 1;
    assert(!GLimp_ApplyFullscreen(2) && !fullscreenOn);
    return 0;
}
"""


class DisplayModes(unittest.TestCase):
    @unittest.skipUnless(COMPILER, "needs a C compiler")
    def test_native_mode_switches(self):
        code = (ROOT / "code/sdl/sdl_glimp.c").read_text()
        start = code.index("static qboolean GLimp_ApplyFullscreen(")
        end = code.index("\n}", code.index("static qboolean GLimp_ApplyFullscreen(", start)) + 2
        with tempfile.TemporaryDirectory() as work:
            Path(work, "test.c").write_text(FAKE + code[start:end] + CHECKS, encoding="utf-8")
            if Path(COMPILER).stem.lower() == "cl":
                args = ["/nologo", "/std:c11", "test.c", "/Fe:test.exe"]
            else:
                args = ["-std=c11", "test.c", "-o", "test.exe"]
            subprocess.run([COMPILER, *args], cwd=work, check=True)
            subprocess.run([str(Path(work, "test.exe"))], cwd=work, check=True, timeout=5)


if __name__ == "__main__":
    unittest.main()
