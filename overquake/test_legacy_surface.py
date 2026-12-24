# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic tests of the production bake and stereo mixer. No game assets."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'code/renderervk').is_dir())
VK=ROOT/'code/renderervk'
OQ='oq_graphicsProfile' in (ROOT/'code/qcommon/graphics_profile.inc').read_text()

def extract(source, name):
    start=source.index(name)
    return source[start:source.index('\n}',start)+2]

PRE=r"""
#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char byte;
#define Q_stristr strstr
#define Q_stricmpn strncmp
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define Com_Clamp(a,b,c) MAX(a,MIN(b,c))
static struct { void *(*Malloc)(size_t); void (*Free)(void*); } ri = { malloc, free };
"""
class VisualAudio(unittest.TestCase):
    def compile(self,body):
        cc=shutil.which('cl') or shutil.which('cc')
        if not cc:self.skipTest('C compiler required')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'qa.c').write_text(PRE+body)
            cmd=['/nologo','/std:c11','qa.c','/Fe:qa.exe'] if Path(cc).stem.lower()=='cl' else ['-std=c11','qa.c','-o','qa.exe','-lm']
            subprocess.run([cc,*cmd],cwd=tmp,check=True)
            subprocess.run([str(Path(tmp)/'qa.exe')],cwd=tmp,check=True)

    def test_bake(self):
        image=(VK/'tr_image.c').read_text()
        kernel=(VK/'legacy_surface.inc').read_text()
        parts=[extract(image,k) for k in ('static int R_ReliefTap(', 'static void R_ReliefFilter(', 'static void R_BakeRelief(')]
        parts.extend([kernel.split('int R_LegacyShaderHint')[0],kernel[kernel.index('static int LM_Group'):kernel.index('static void LM_Free')]])
        if OQ:parts.insert(0,'#define LEGACY_OQ')
        else:parts.append(extract(image,'static void R_MapMip('))
        self.compile('\n'.join(parts)+r"""
int main(void) {
    byte a[4096],b[12288],c[12288];
    memset(a,128,sizeof a);
    for(int i=3;i<4096;i+=4)a[i]=255;
    a[0]=255;a[1]=20;
    assert(LM_Group("textures/sky/cloud")==-1 && LM_Group("models/players/head_red")==-1);
    assert(LM_Group("textures/ova_gore/gibs/flesh_red.tga")==LM_GIB);
    assert(LM_Class("textures/steel")==LM_METAL);
    assert(LM_Class("models/rubber_grip")==LM_RUBBER);
    assert(LM_Class("models/cloth")==LM_CLOTH && LM_Class("face")==LM_SKIN_TONE);
    assert(LM_Class("models/organic")==LM_FLESH && LM_Protected("emissive"));
    assert(LM_Class("stone/rock")==LM_STONE && LM_Class("cement")==LM_CONCRETE);
    assert(LM_Class("wood")==LM_WOOD && LM_Class("plastic")==LM_POLYMER);
    LM_Bake(b,a,32,32,LM_WORLD,LM_METAL);
    LM_Bake(c,a,32,32,LM_WORLD,LM_METAL);
    assert(!memcmp(b,c,sizeof b) && !memcmp(a,b,4));
    assert(LM_Hash(a,4096,1)!=LM_Hash(a,4096,2));
    LM_Bake(c,a,32,32,LM_GIB,LM_UNKNOWN);
    assert(!memcmp(c,a,sizeof a));
    assert(memcmp(c+8192,b+8192,4096));
    for(int i=0;i<1024;i++)memset(a+4*i,45+4*(i%32),3);
    LM_Bake(c,a,32,32,LM_SKIN,LM_UNKNOWN);
    assert(!memcmp(c,a,sizeof a));
    for(int i=0;i<1024;i++) {
        const byte *n=c+4096+i*4,*p=n+4096;
        assert(n[0]==128 && n[1]==128 && n[2]==255);
#ifdef LEGACY_OQ
        assert(p[1]==226 && p[2]==0 && p[3]==255);
#else
        assert(p[0]==29 && p[1]==0 && n[3]==255);
#endif
    }
    for(int i=0;i<1024;i++){
        memset(a+4*i,125,3);
        if(i%32>=16){a[4*i]=214;a[4*i+1]=20;a[4*i+2]=10;}
    }
    LM_Bake(b,a,32,32,LM_GUN,LM_METAL);
    assert(!memcmp(a,b,sizeof a));
    for(int x=13;x<19;x++) {
        const byte *n=b+4096+4*(32*15+x);
        assert(n[0]==128 && n[1]==128);
    }
#ifdef LEGACY_OQ
    int channel=2;
#else
    int channel=1;
#endif
    assert(b[8192+4*(32*12+6)+channel]>90);
    assert(b[8192+4*(32*12+23)+channel]==0);
    for(int i=0;i<1024;i++)memset(a+4*i,132,3);
    LM_Bake(c,a,32,32,LM_WORLD,LM_STONE);
    for(int i=0;i<1024;i++){
        const byte *n=c+4096+i*4;
        assert(n[0]==128 && n[1]==128 && n[2]==255);
#ifndef LEGACY_OQ
        assert(n[3]==255);
#endif
    }
#ifndef LEGACY_OQ
    byte px[8]={0,0,0,255,255,255,255,255};
    R_MapMip(px,1,2);
    assert(px[0]==188 && px[1]==188 && px[2]==188 && px[3]==255);
#endif
    return 0;
}
""")

    def test_stereo(self):
        mix=(ROOT/'code/client/snd_mix.c').read_text()
        self.compile(('#define LEGACY_OQ\n' if OQ else '')+r"""
#define SND_CHUNK_SIZE 8
typedef struct sndBuffer {short sndChunk[8];struct sndBuffer *next;} sndBuffer;
typedef struct {int soundChannels; sndBuffer *soundData;} sfx_t;
typedef struct {int doppler,leftvol,rightvol; float oldDopplerScale,dopplerScale;} channel_t;
typedef struct {int left,right;} portable_samplepair_t;
static portable_samplepair_t paintbuffer[16];
static int snd_vol=128;
"""+extract(mix,'static void S_PaintChannelFrom16_scalar(')+r"""
int main(void) {
    sndBuffer data={{2000,-800,2000,-800,2000,-800,2000,-800},NULL};
    sfx_t s={2,&data};
    channel_t ch={1,2,2,1.f,1.5f};
    S_PaintChannelFrom16_scalar(&ch,&s,12,0,0);
    for(int i=0;i<12;i++)assert(paintbuffer[i].left==2000 && paintbuffer[i].right==-800);
    ch.doppler=0;
    S_PaintChannelFrom16_scalar(&ch,&s,2,3,12);
    assert(paintbuffer[13].left==2000 && paintbuffer[13].right==-800);
#ifdef LEGACY_OQ
    data.sndChunk[0]=32767; data.sndChunk[1]=-32768;
    ch.leftvol=ch.rightvol=255; snd_vol=510;
    S_PaintChannelFrom16_scalar(&ch,&s,1,0,14);
    assert(paintbuffer[14].left==((32767LL*255*510)>>8) && paintbuffer[14].right==-16646400);
#endif
    return 0;
}
""")

    def test_weapon_surface(self):
        import io
        import sys
        from zipfile import ZipFile
        from PIL import Image
        directory=ROOT/('overquake/weapons' if OQ else 'tools/ova')
        sys.path.insert(0,str(directory))
        try:
            import prepare_ql_weapon_materials as materials
        finally:
            sys.path.pop(0)
        texture=Image.new("RGBA",(64,64),(118,118,118,255))
        for x,colour in [(15,(236,236,236,255)),(32,(222,30,26,255)),(53,(96,96,96,0))]:
            texture.paste(colour,(x,0,x+6,64))
        raw=io.BytesIO()
        texture.save(raw,format='PNG')
        with ZipFile(io.BytesIO(),'w') as archive:
            archive.writestr('synthetic.png',raw.getvalue())
            detail,metal=materials.surface_detail(archive,'synthetic.png')
        scale=materials.SIZE//64
        idx=lambda x:materials.SIZE*materials.SIZE//2+x*scale
        self.assertEqual(set(detail),{128})
        self.assertGreater(metal[idx(8)],240)
        self.assertLess(metal[idx(35)],5)
        self.assertLess(metal[idx(56)],5)

    def test_pose(self):
        path=ROOT/('code/cgame' if OQ else 'gamecode/code/cgame')/'gib_pose.inc'
        self.compile(r"""
typedef float vec3_t[3];
typedef int qhandle_t;
typedef struct {int hModel,frame,reType; vec3_t origin,oldorigin,axis[3]; byte shaderRGBA[4];float radius;} refEntity_t;
typedef struct {struct {int number,clientNum,eFlags;struct {vec3_t trDelta;} pos;} currentState;} centity_t;
typedef struct {int integer;} vmCvar_t;
typedef struct {int startsolid,allsolid;float fraction;} trace_t;
#define MAX_CLIENTS 2
#define EF_DEAD 1
#define EF_NODRAW 2
#define EF_TELEPORT_BIT 4
#define RT_SPRITE 1
#define Q_stricmp strcmp
#define VEC(e) do {for(int j=0;j<3;j++){e;}}while(0)
#define VectorCopy(a,b) VEC((b)[j]=(a)[j])
#define VectorClear(a) VEC((a)[j]=0)
#define VectorMA(a,k,b,c) VEC((c)[j]=(a)[j]+(k)*(b)[j])
#define VectorAdd(a,b,c) VEC((c)[j]=(a)[j]+(b)[j])
#define VectorSubtract(a,b,c) VEC((c)[j]=(a)[j]-(b)[j])
#define VectorScale(a,k,c) VEC((c)[j]=(a)[j]*(k))
#define DotProduct(a,b) ((a)[0]*(b)[0]+(a)[1]*(b)[1]+(a)[2]*(b)[2])
#define VectorLength(a) sqrtf(DotProduct(a,a))
static struct {int time;} cg;
static centity_t cg_entities[2];
static refEntity_t drawn;
static void trap_R_AddRefEntityToScene(const refEntity_t *r){drawn=*r;}
#define trap_Cvar_Register(c,...) (c)->integer=1
#define trap_Cvar_VariableStringBuffer(k,b,n) strcpy(b,!strcmp(k,"cl_renderer")?"vulkan":"1")
#define CG_Printf(...) ((void)0)
#define trap_R_ModelBounds(m,lo,hi) do{VectorClear(lo);VectorClear(hi);lo[2]=-20;hi[1]=24;}while(0)
#define CG_PositionEntityOnTag(a,b,...) VectorCopy((b)->origin,(a)->origin)
#define CG_Trace(t,...) do{memset(t,0,sizeof(*(t)));(t)->fraction=1;}while(0)
""" + path.read_text() + r"""
int main(void) {
 refEntity_t leg={1},body={2},head={3},physical={4},saved;
 vec3_t zero={0},faraway={60,0,0};
 centity_t *e=&cg_entities[0];
 unsigned first,last;
 CG_ClearGibPoses();
 head.origin[2]=33;body.origin[2]=18;body.axis[2][2]=1;leg.axis[1][1]=1;
 body.shaderRGBA[1]=32;physical.shaderRGBA[1]=255;physical.axis[0][0]=1;
 e->currentState.pos.trDelta[0]=120;
 saved=physical;
 #define RECORD() CG_RecordGibPose(e,&leg,&body,&head)
 cg.time=100;RECORD();cg.time=251;CG_StartGibPose(0,zero);assert(!gibSource);
 RECORD();cg.time=249;CG_StartGibPose(0,zero);assert(!gibSource);
 RECORD();e->currentState.eFlags=4;CG_StartGibPose(0,zero);assert(!gibSource);
 RECORD();CG_StartGibPose(0,faraway);assert(!gibSource);
 RECORD();CG_ForgetGibPose(0);CG_StartGibPose(0,zero);assert(!gibSource);
 RECORD();CG_StartGibPose(0,zero);assert(gibSource);
 {
  vec3_t left={0,9,-12},right={0,-9,-12};
  unsigned a=CG_LinkGibPose(5,0,left,zero),b=CG_LinkGibPose(5,1,right,zero);
  assert(a && b && left[1]+gibDraw[a&255].offset[1]>0 && right[1]+gibDraw[b&255].offset[1]<0);
 }
 first=CG_LinkGibPose(0,0,zero,zero);assert(first);
 CG_DrawGibPose(first,&physical);assert(drawn.origin[2]==19 && drawn.shaderRGBA[1]<255);
 cg.time+=48;CG_DrawGibPose(first,&physical);
 assert(fabsf(drawn.origin[2]-9.5f)<.001f && drawn.origin[0]>0);
 cg.time+=48;CG_DrawGibPose(first,&physical);
 assert(!memcmp(&saved,&drawn,sizeof(saved)) && !memcmp(&saved,&physical,sizeof(saved)));
 cg.time-=96;
 for(int i=0;i<256;i++)last=CG_LinkGibPose(8,0,zero,zero);
 CG_DrawGibPose(first,&physical);assert(drawn.origin[2]==0);
 CG_DrawGibPose(last,&physical);assert(drawn.origin[2]<0);
 CG_StartGibPose(0,zero);assert(!gibSource);
 CG_ClearGibPoses();CG_DrawGibPose(last,&physical);assert(drawn.origin[2]==0);
 return 0;
}
""")

    def test_remote_gate(self):
        if OQ:
            bsp=(VK/'tr_bsp.c').read_text()
            self.assertIn('tr.localMaterials=ri.Cvar_VariableIntegerValue("sv_running");',bsp)
            self.assertIn('if(!tr.localMaterials)return;',bsp)
            self.assertIn('!tr.localMaterials && group!=LM_GIB',(VK/'legacy_surface.inc').read_text())
        self.assertIn('used>=128',(VK/'blood_surface.inc').read_text())

if __name__=='__main__':unittest.main()
