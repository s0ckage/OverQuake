# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile production console routines against an isolated text ring."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'code/client/cl_console.c').read_text(encoding='latin1')


def function(signature):
    start = SOURCE.index(signature)
    return SOURCE[start:SOURCE.index('\n}', start) + 2] + '\n'


class Console(unittest.TestCase):
    def test_display(self):
        program = r"""
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define ColorIndex(c) 7
#define Com_Memcpy memcpy
#define Com_Memset memset
#define CON_TEXTSIZE 1024
#define KEYCATCH_UI 1
#define KEYCATCH_CGAME 2
#define KEYCATCH_MESSAGE 4
#define NUM_CON_TIMES 4
typedef int qboolean;
typedef struct {int modified;float value;int integer;} cvar_t;
static cvar_t scaleVar={1,1,0},*con_scale=&scaleVar;
enum {qfalse,qtrue};
static int calls,fail,clears,catcher;
static void *allocate(size_t n) {
    assert(n>0 && n<=CON_TEXTSIZE*sizeof(uint32_t));
    calls++;
    return fail?NULL:malloc(n);
}
#define malloc allocate
static struct {int realtime;struct {int vidWidth,vidHeight;} glconfig;float con_factor;} cls;
static void Con_ClearNotify(void){clears++;}
static int Key_GetCatcher(void){return catcher;}
#define CON_MAXLINEWIDTH 1000
#define CON_CELL_WIDTH 12
#define CON_CELL_HEIGHT 24
#define CON_MAX_IMAGES 1
#define CON_MAX_AVATARS 1
#define SCREEN_WIDTH 640
typedef float vec4_t[4];
typedef union {float f;int i;} floatint_t;
enum {CG_CHAT_BAR_Y,CG_CHAT_BAR_WIDTH,CG_CHAT_FIELD_CHARS};
static struct {
    int linewidth,totallines,x,current,display,xadjust,scrollPos,searchStarted,markMode;
    struct {int line,rows;char url[1];} images[1];
    struct {int line,steamId;char icon[1];} avatars[1];
    short text[CON_TEXTSIZE];int lineBorn[4],times[4];
} con;
static struct {int widthInChars;} chatField;
static struct {float adv;} chatMetrics;
static int chat_team,chat_playerNum,cgvm=1,bar=640,measures,labelX,editX;
static int VM_Call(int vm,int arg){
    floatint_t f;
    if(arg==CG_CHAT_FIELD_CHARS)return bar==640?73:30;
    f.f=arg==CG_CHAT_BAR_WIDTH?bar:413;
    return f.i;
}
#define Con_MeasureFont(m,s) ((m)->adv=14,measures++)
#define SCR_AdjustFrom640(x,y,w,h) (*(x)*=cls.glconfig.vidWidth/640.0f)
#define SCR_FillRect(...) ((void)0)
#define Con_DrawStringTTF(x,...) (labelX=(x))
#define Con_DrawFieldTTF(t,x,...) (editX=(x))
""" + function("void Con_Linefeed(") + function("void Con_CheckResize(") + function("void Con_DrawNotify(") + r"""
int main(void){
    con.linewidth=-1;cls.glconfig.vidWidth=960;
    Con_CheckResize();assert(con.linewidth==78 && !calls);
    con.current=con.totallines+1;con.x=60;
    con.text[78]=0x241;con.text[0]=0x342;
    cls.glconfig.vidWidth=480;fail=1;Con_CheckResize();assert(con.linewidth==78);
    fail=0;Con_CheckResize();assert(con.linewidth==38 && !con.x && calls==2);
    assert(con.text[(con.current-1)*38]==0x241 && con.text[(con.current-2)*38]==0x342);
    for(int i=0;i<500;i++)Con_CheckResize();
    assert(calls==2);
    catcher=KEYCATCH_MESSAGE|KEYCATCH_UI;Con_DrawNotify();assert(!measures);
    catcher=KEYCATCH_MESSAGE;
    const int widths[]={640,1280,1920,3440,3840};
    for(int i=0;i<5;i++)for(int mode=0;mode<3;mode++)for(int inter=0;inter<2;inter++){
        cls.glconfig.vidWidth=widths[i];
        bar=inter?300:640;chat_team=mode==1;chat_playerNum=mode==2?1:-1;
        Con_DrawNotify();
        assert(editX>=labelX+(mode==2?7:mode==1?10:5)*14);
        assert(chatField.widthInChars>0 && editX+14*(chatField.widthInChars+1)<=(bar-6)*widths[i]/640);
    }
    assert(measures==1);
    return 0;
}
"""
        self.run_display(program)

    def test_score_and_accuracy_visibility(self):
        source = (ROOT / 'code/cgame/cg_draw.c').read_text(encoding='latin1')

        def draw(signature):
            begin = source.index(signature)
            return source[begin:source.index('\n}', begin) + 2] + '\n'

        program = r"""
#include <assert.h>
#include <string.h>
#include <stddef.h>
#define ARRAY_LEN(x) (sizeof(x)/sizeof((x)[0]))
typedef int qboolean;
enum {qtrue=1,qfalse=0,PM_INTERMISSION=2,PM_SPECTATOR=3,PM_DEAD=4,PMF_FOLLOW=1,
    WINDOW_VISIBLE=1,KEYCATCH_UI=1,KEYCATCH_CGAME=2};
static struct {struct {int pm_type,pm_flags;} predictedPlayerState;
    int warmup,showScores,showJoinMenu,scoreBoardShowing,deferredPlayerLoading;
    int time,accShowing,accRequestTime;} cg;
static struct {int integer;} cg_paused;
typedef struct {struct {int flags;} window;} menuDef_t;
static menuDef_t a,b,c,*menuScoreboard=&a,*menuEndScoreboard=&b,*menuStats=&c;
static char *cg_inGameScoreboards[]={"1","2","3"},*cg_endScoreboards[]={"4","5"};
static int catcher,paints,selection,requests;
#define Menus_CloseByName(x) ((void)0)
#define CG_StartMenuCursor() ((void)0)
#define Menus_Activate(m) ((m)->window.flags|=WINDOW_VISIBLE)
#define Menu_Paint(m,x) (paints++)
#define CG_SetScoreSelection(m) (selection++)
#define CG_LoadDeferredPlayers() ((void)0)
#define trap_Key_GetCatcher() catcher
#define trap_Key_SetCatcher(v) (catcher=(v))
static void trap_SendClientCommand(const char *s){assert(!strcmp(s,"acc"));requests++;}
""" + draw("static qboolean CG_DrawScoreboard(") + draw("static void CG_DrawAccuracyPanel(") + r"""
int main(void){
    cg.warmup=1;assert(!CG_DrawScoreboard() && !paints);
    cg.showScores=1;assert(CG_DrawScoreboard() && paints==1 && selection==1);
    assert(CG_DrawScoreboard() && paints==2 && selection==1);
    cg_paused.integer=1;assert(!CG_DrawScoreboard());
    cg_paused.integer=cg.showScores=cg.warmup=0;
    cg.predictedPlayerState.pm_type=PM_DEAD;assert(CG_DrawScoreboard());
    cg.predictedPlayerState.pm_type=PM_INTERMISSION;assert(CG_DrawScoreboard() && (catcher&KEYCATCH_CGAME));
    cg.scoreBoardShowing=1;cg.predictedPlayerState.pm_type=0;assert(!CG_DrawScoreboard() && !catcher);
    cg.time=1600;CG_DrawAccuracyPanel();assert(!requests);
    cg.accShowing=1;cg.predictedPlayerState.pm_type=PM_SPECTATOR;
    CG_DrawAccuracyPanel();assert(!requests);
    cg.predictedPlayerState.pm_flags=PMF_FOLLOW;
    CG_DrawAccuracyPanel();assert(requests==1);
    cg.time=2600;CG_DrawAccuracyPanel();assert(requests==1);
    cg.time=2601;CG_DrawAccuracyPanel();assert(requests==2);
    return 0;
}
"""
        self.run_display(program)

    def run_display(self, program):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'display.c'
            src.write_text(program)
            msvc = bool(shutil.which('cl'))
            exe = src.with_suffix('.exe' if msvc else '')
            cmd = (['cl', '/nologo', '/std:c11', src.name] if msvc else
                   ['cc', '-std=c11', src.name, '-o', str(exe)])
            subprocess.run(cmd, cwd=tmp, check=True)
            subprocess.run([exe], cwd=tmp, check=True)


if __name__ == '__main__':
    unittest.main()
