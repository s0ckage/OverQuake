# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the client policy functions without requiring installed game data."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / 'code' / name).read_text(encoding='utf-8')


def function(text, signature):
    start = text.index(signature)
    return text[start:text.index('\n}', start) + 2]


class ClientPolicyTests(unittest.TestCase):
    def test_hud_version(self):
        hud = source('cgame/cg_draw.c')
        self.assertNotIn('CG_DrawVersion', hud)
        self.assertNotIn('PRODUCT_VERSION', hud)
        self.assertIn('CONSOLE_PRODUCT_VERSION', source('client/cl_console.c'))

    def test_visibility_consumers(self):
        for file, signature in (
            ('cg_weapons.c', 'void CG_BrightWeaponOutline('),
            ('cg_weapons.c', 'qboolean CG_BrightWeapon('),
            ('cg_weapons.c', 'static float CG_LightningOpacity('),
            ('cg_weapons.c', 'static void CG_LightningBolt('),
            ('cg_view.c', 'static int CG_CalcFov(void) {'),
        ):
            with self.subTest(file=file, function=signature):
                self.assertIn('CG_PresentationExtras()', function(source('cgame/' + file), signature))
        outline = function(source('cgame/cg_players.c'), 'static void CG_AddPlayerOutline(')
        for role in ('own', 'team', 'enemy'):
            for suffix in ('', 'Color', 'Edge'):
                self.assertIn(f'cg_{role}Outline{suffix}.integer', outline)
        self.assertIn('own && !cg.renderingThirdPerson', outline)
        weapons = source('cgame/cg_weapons.c')
        carried = weapons.split('outlined = !ps &&', 1)[1].split(';', 1)[0]
        for block in (outline, carried, function(weapons, 'static void CG_WeaponOutlineForRole(')):
            self.assertNotIn('CG_PresentationExtras()', block)
            self.assertNotIn('RF_DEPTHHACK', block)
        for guard in ('PW_INVIS', 'PW_FREEZE', 'EF_DEAD'):
            self.assertIn(guard, outline)
            self.assertIn(guard, carried)
        self.assertIn('cg_skipItems.integer && CG_PresentationExtras()', source('cgame/cg_ents.c'))
        for path in ('renderergl1', 'renderergl2', 'renderervk'):
            text = source(path + '/tr_shader.c')
            self.assertNotIn('r_picmipExplosions', text)
            section = text.split('"nopicmip"')[-1].split('continue;')[0]
            self.assertIn('shader.noPicMip =', section)

    def test_compiled_policy(self):
        compiler = shutil.which('cc') or shutil.which('clang') or shutil.which('cl')
        if not compiler:
            self.skipTest('Run with a C compiler on PATH')
        graphics = source('qcommon/graphics_profile.inc')
        program = r'''
#include <assert.h>
#include <string.h>
#include <stdlib.h>
#ifdef _MSC_VER
#define Q_stricmp _stricmp
#else
#include <strings.h>
#define Q_stricmp strcasecmp
#endif
#define Q_stristr strstr
#define ID_INLINE inline
#define qfalse 0
#define qtrue 1
#define PACKET_BACKUP 32
#define PACKET_MASK 31
enum {CA_DISCONNECTED, CA_LOADING, CA_ACTIVE};
enum {PERS_SPAWN_COUNT=0, EF_TELEPORT_BIT=4, SNAPFLAG_SERVERCOUNT=8};
typedef int qboolean;
typedef struct {int valid,messageNum,serverTime,snapFlags;
    struct {int clientNum, eFlags, persistant[1];} ps;} clSnapshot_t;
static struct { int state,demoplaying; } clc;
static struct { int configRoundEndTime,configRoundEnded;
    clSnapshot_t snap,snapshots[PACKET_BACKUP]; } cl;
static struct {int demoPlayback;} cg;
static struct {int svCheats;} cgs;
'''
        program += graphics[graphics.index('enum { GFX_CUSTOM'):graphics.index('static int Gfx_Backend')]
        program += function(graphics, 'static const char *Gfx_Value(') + '\n'
        program += function(source('cgame/cg_local.h'), 'static ID_INLINE qboolean CG_PresentationExtras(') + '\n'
        program += function(source('client/cl_cgame.c'), 'int CL_ConfigSaveWindow(') + '\n'
        program += r'''
static void reset(void) {
    memset(&cl,0,sizeof(cl));
    clc.state=CA_ACTIVE;
    clc.demoplaying=0;
    cl.configRoundEnded=1;
    cl.configRoundEndTime=930;
    cl.snap.messageNum=40;
    cl.snap.serverTime=1000;
    cl.snap.valid=1;
    for(int j=1;j<32;j++){
        clSnapshot_t *s=&cl.snapshots[(40-j)&31];
        s->valid=1;
        s->messageNum=40-j;
        s->serverTime=1000-j*10;
    }
}
int main(void) {
    assert(!CG_PresentationExtras());
    cg.demoPlayback=1; assert(CG_PresentationExtras());
    cg.demoPlayback=0; cgs.svCheats=1; assert(CG_PresentationExtras());
    reset(); cl.configRoundEnded=0; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.configRoundEndTime=980; assert(CL_ConfigSaveWindow()<0);
    cl.configRoundEndTime=950; assert(CL_ConfigSaveWindow()==1);
    assert(CL_ConfigSaveWindow()<0);
    reset(); cl.configRoundEndTime=600; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.snapshots[7].ps.eFlags=EF_TELEPORT_BIT; assert(CL_ConfigSaveWindow()<0);
    cl.snapshots[7].ps.eFlags=0; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.snapshots[0].ps.persistant[0]=1; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.snapshots[0].valid=0; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.snapshots[0].ps.clientNum=2; assert(CL_ConfigSaveWindow()<0);
    reset(); cl.snapshots[0].snapFlags=SNAPFLAG_SERVERCOUNT; assert(CL_ConfigSaveWindow()<0);
    reset(); clc.demoplaying=1; assert(CL_ConfigSaveWindow()<0);
    reset(); clc.state=CA_LOADING; assert(CL_ConfigSaveWindow()<0);
    clc.state=CA_DISCONNECTED; assert(CL_ConfigSaveWindow()==0);
    const char *names[]={"r_gamma","r_bloomSceneIntensity","r_contrast","r_mapGreyScale",
        "r_overBrightBits","r_mapOverBrightBits","r_enablePostProcess",
        "r_enableColorCorrect","r_enableBloom","r_bloomBrightThreshold"};
    const double balanced[]={1.34,.85,1,0,1,2,1,1,1,.94};
    const double visibility[]={1.35,1,1,0,1,2,0,0,0,1};
    const double high[]={1.32,1,.92,0,1,2,1,1,1,.88};
    for(int path=1;path<=4;path*=2) for(int id=GFX_VISIBILITY;id<=GFX_HIGH;id++)
      for(int i=0;i<10;i++){
        int found=0;
        for(size_t j=0;j<sizeof(gfxOptions)/sizeof(gfxOptions[0]);j++){
            const gfxOption_t *o=&gfxOptions[j];
            if((o->paths&path) && !Q_stricmp(o->name,names[i])){
                if(!Q_stricmp(o->name,"r_mapGreyScale")) {
                    for(int preset=1;preset<=GFX_HIGH;preset++)
                        assert(!*Gfx_Value(o,preset,path));
                } else {
                    double expected=(id==GFX_HIGH?high:id==GFX_BALANCED?balanced:visibility)[i];
                    if(path!=GFX_VK && id==GFX_HIGH && i==2)expected=1;
                    if(path!=GFX_VK && id==GFX_HIGH && i==9)expected=.25;
                    if(path!=GFX_VK && id==GFX_VISIBILITY && i==1)expected=.2;
                    assert(atof(Gfx_Value(o,id,path))==expected);
                }
                if(i>=6 && i<=8) assert(atof(Gfx_Value(o,GFX_COMPETITIVE,path))==0);
                if(i>=6 && i<=8) assert(atof(Gfx_Value(o,GFX_CINEMA,path))==1);
                found++;
            }
        }
        assert(found==1);
      }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            (tmp / 'policy.c').write_text(program, encoding='utf-8')
            # The production option table includes this file beside the source.
            shutil.copyfile(ROOT / 'code/qcommon/graphics_profiles.def', tmp / 'graphics_profiles.def')
            if Path(compiler).stem.lower() == 'cl':
                args = ['/nologo', '/std:c11', 'policy.c', '/Fe:policy.exe']
            else:
                args = ['-std=c11', 'policy.c', '-o', 'policy.exe']
            subprocess.run([compiler, *args], cwd=tmp, check=True)
            subprocess.run([str(tmp / 'policy.exe')], cwd=tmp, check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
