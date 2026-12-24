# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile and exercise the client video filename allocator."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class VideoNames(unittest.TestCase):
    def test_extension_suffix_and_exhaustion(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / "code/client/cl_avi.c").read_text(encoding="latin1")
        start = text.index("static qboolean CL_VideoFileName(")
        program = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef int qboolean;
enum {qfalse, qtrue};
typedef struct {int tm_year,tm_mon,tm_mday,tm_hour,tm_min,tm_sec;} qtime_t;
#define Com_RealTime(t) memset(t,0,sizeof(*(t)))
#define Com_sprintf snprintf
#define Com_Printf(...) ((void)0)
static int busy;
static int FS_FileExists(const char* path) {
    assert(strlen(path)<64);
    assert(strstr(path, ".mp4") || strstr(path, ".avi"));
    return busy-- > 0;
}
""" + text[start:text.index("\n}", start)+2] + r"""
int main(void) {
    char name[64], stem[110];
    memset(stem, 'X', sizeof(stem)-1);
    stem[sizeof(stem)-1]=0;
    busy=0;
    assert(CL_VideoFileName(name,sizeof(name),"test_123","mp4"));
    assert(!strcmp(name,"videos/test_123.mp4"));
    busy=998;
    assert(CL_VideoFileName(name,sizeof(name),stem,"mp4"));
    assert(strlen(name)==63 && !strcmp(name+55,"_999.mp4"));
    busy=999;
    assert(!CL_VideoFileName(name,sizeof(name),stem,"avi"));
    busy=1;
    assert(CL_VideoFileName(name,sizeof(name),"/","avi"));
    assert(strstr(name,"_2.avi"));
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "names.c").write_text(program)
            args = (["cl", "/nologo", "/std:c11", "names.c"] if shutil.which("cl")
                    else ["cc", "-std=c11", "names.c", "-o", "names"])
            subprocess.run(args, check=True, cwd=path)
            subprocess.run([path / ("names.exe" if shutil.which("cl") else "names")], check=True)


if __name__ == "__main__":
    unittest.main()
