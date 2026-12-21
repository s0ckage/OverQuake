// SPDX-License-Identifier: GPL-2.0-or-later
// Live layer above the original Cycles frames. Game data is resolved by the
// client's virtual filesystem and is never written back into the movie.
#include "snd_codec.h"
typedef struct { int first,count,loop,fps; } oqClip_t;
enum { RUN_GESTURE=6, RUN_STAND=11, RUN_CROUCH=13, RUN_FORWARD=15, RUN_IDLE=22 };
static struct {
    refEntity_t legs,torso,head,gun;
    oqClip_t clips[RUN_IDLE+1];
    float call;
    qboolean ready;
} runner;

#define RUN_START .14f
#define RUN_CYCLES 7.6f
static float Intro_Travel(float elapsed) {
    return Com_Clamp(0,1,(elapsed-RUN_START)/(69/36.f+intro.delay-RUN_START));
}

// Measure the audible interval, ignoring codec padding. Time the flash
// 80 ms before its end, without pitch shifting the local voice.
static void Intro_Sound(const char *path,float at,float gain,qboolean voice){
    snd_info_t info={0};
    int first=0,last,start,stop,peak=0,stride;
    short *pcm=(short *)intro.audio;
    qboolean foot=!voice && strstr(path,"/footsteps/")!=NULL;
    byte *data;
    if(!Cvar_VariableIntegerValue("s_initsound"))return;
    data=S_CodecLoad(path,&info);
    if(!data)return;
    if(info.rate<8000 || info.rate>96000 || info.width!=2 || info.channels<1 || info.channels>2 || info.dataofs<0)
        goto done;
    stride=2*info.channels;
    last=MIN(info.samples,info.size/stride);
    if(last<1)goto done;
    {
        const short *sound=(const short *)(data+info.dataofs);
        if(voice){
            for(int i=0;i<last;i++){
                int amplitude=abs(sound[i*info.channels]);
                if(amplitude>peak)peak=amplitude;
            }
            if(!peak)goto done;
            while(last>0 && abs(sound[(last-1)*info.channels])<=peak/25)--last;
            while(first<last && abs(sound[first*info.channels])<=peak/25)++first;
            int duration=(int)((double)(last-first)*STRIKE_RATE/info.rate);
            int delay=STRIKE_LEAD+(int)Com_Clamp(0,STRIKE_RATE*2,duration-STRIKE_RATE);
            intro.delay=delay/(float)STRIKE_RATE;
            // Insert silence before the rising charge. The taunt fills it.
            // Undo the initial lead before inserting both pauses together.
            memmove(pcm,pcm+2*STRIKE_LEAD,4*STRIKE_SAMPLES);
            int split=STRIKE_RATE*83/100;
            memmove(pcm+2*(split+delay),pcm+2*split,4*(STRIKE_SAMPLES-split));
            memset(pcm+2*split,0,4*delay);
            for(int i=0;i<440;i++)for(int c=0;c<2;c++){
                pcm[2*(split-1-i)+c]=(short)(pcm[2*(split-1-i)+c]*i/440);
                pcm[2*(split+delay+i)+c]=(short)(pcm[2*(split+delay+i)+c]*i/440);
            }
            start=MAX(0,STRIKE_RATE*69/36+delay+STRIKE_RATE*8/100-duration);
            runner.call=start/(float)STRIKE_RATE;
            gain=MIN(2.f,27500.f/peak);
            Com_DPrintf("Intro voice: %i ms, impact at %i ms\n",duration*1000/STRIKE_RATE,(int)((69/36.f+intro.delay)*1000));
        }else if(foot){
            start=(int)(at*STRIKE_RATE);
            for(int i=0;i<last;i++)peak=MAX(peak,abs(sound[i*info.channels]));
            if(!peak)goto done;
            gain*=MIN(5.f,16000.f/peak);
            while(first<last && abs(sound[first*info.channels])<peak/32)++first;
            Com_DPrintf("Intro footstep: %s at %i ms\n",path,(int)(1000*at));
        }else start=(int)((at+intro.delay)*STRIKE_RATE);
        stop=MIN(STRIKE_CAP,start+(int)((double)(last-first)*STRIKE_RATE/info.rate));
        float pan=foot?-.76f+.84f*Intro_Travel(at):0;
        if(foot)stop=MIN(stop,(int)((69/36.f+intro.delay)*STRIKE_RATE));
        for(int i=start;i<stop;i++){
            int src=first+(int)((double)(i-start)*info.rate/STRIKE_RATE);
            float volume=gain*MIN(1.f,(stop-i)/880.f);
            for(int c=0;c<2;c++){
                int j=2*i+c;
                pcm[j]=(short)Com_Clamp(-32000,32000,pcm[j]*(voice?.68f:1.f)+sound[src*info.channels]*volume*sqrtf(1+(c?pan:-pan)));
            }
        }
    }
done:
    Hunk_FreeTempMemory(data);
}

static qboolean Intro_Part(refEntity_t *e,const char *model,const char *part){
    e->hModel=re.RegisterModel(va("models/players/%s/%s.md3",model,part));
    e->customSkin=re.RegisterSkin(va("models/players/%s/%s_default.skin",model,part));
    return e->hModel && e->customSkin;
}
static void Intro_LoadRunner(void){
    // Resolve the intro actor from the installed game, never the player's
    // multiplayer profile. Skip this layer when the local files are absent.
    static const char model[]="doom";
    char *line;
    void *cfg=NULL;
    int n=0;
    memset(&runner,0,sizeof(runner));
    if(FS_ReadFile(va("models/players/%s/animation.cfg",model),&cfg)<0)return;
    line=(char*)cfg;
    while(line && *line && n<=RUN_IDLE){
        char *next=strchr(line,'\n');
        oqClip_t c;
        if(next)*next++=0;
        if(sscanf(line,"%d %d %d %d",&c.first,&c.count,&c.loop,&c.fps)==4){
            if(c.first<0 || c.first>4096 || c.count==0 || c.count>1024 || c.count< -1024)break;
            runner.clips[n++]=c;
        }
        line=next;
    }
    FS_FreeFile(cfg);
    if(n<=RUN_IDLE)return;
    int offset=runner.clips[RUN_CROUCH].first-runner.clips[RUN_GESTURE].first;
    for(n=RUN_CROUCH;n<=RUN_IDLE;n++)runner.clips[n].first-=offset;
    if(!Intro_Part(&runner.legs,model,"lower") || !Intro_Part(&runner.torso,model,"upper") ||
       !Intro_Part(&runner.head,model,"head"))return;
    runner.gun.hModel=re.RegisterModel("models/weapons2/rocketl/rocketl.md3");
    if(!runner.gun.hModel)return;
    Intro_Sound(va("sound/player/%s/taunt.wav",model),0,1,qtrue);
    // Left and right foot plants occur near frames 3.5 and 8 of the nine-frame run.
    // Use the same travel clock as the legs, including the measured shout length.
    for(int step=0;step<(int)(2*RUN_CYCLES);step++){
        float travel=(3.5f/9.f+.5f*step)/RUN_CYCLES;
        float at=RUN_START+travel*(69/36.f+intro.delay-RUN_START);
        float gain=(.43f+.43f*travel)*(at>=runner.call?.57f:1.f);
        Intro_Sound(va("sound/player/footsteps/boot%i.ogg",1+step%4),at,gain,qfalse);
    }
    runner.ready=qtrue;
    Com_DPrintf("OverQuake intro: local doom/default, rocket launcher ready\n");
}
static void Intro_Animate(refEntity_t *e,int clip,float u,qboolean cycle){
    oqClip_t c=runner.clips[clip];
    int frames=abs(c.count);
    float f=cycle?fmodf(u*frames,frames):Com_Clamp(0,1,u)*(frames-1);
    int first=(int)f,next=cycle?(first+1)%frames:MIN(first+1,frames-1);
    e->oldframe=c.first+(c.count<0?frames-first-1:first);
    e->frame=c.first+(c.count<0?frames-next-1:next);
    e->backlerp=1-(f-first);
}
static void Intro_Attach(refEntity_t *child,refEntity_t *parent,const char *name){
    orientation_t tag;
    re.LerpTag(&tag,parent->hModel,parent->oldframe,parent->frame,1-parent->backlerp,name);
    VectorCopy(parent->origin,child->origin);
    for(int i=0;i<3;i++)VectorMA(child->origin,tag.origin[i],parent->axis[i],child->origin);
    MatrixMultiply(tag.axis,parent->axis,child->axis);
}
static void Intro_Runner(float t,float elapsed,int height){
    refdef_t view={0};
    refEntity_t *e[]={&runner.legs,&runner.torso,&runner.head,&runner.gun};
    vec3_t angles={0,-90,0},light;
    float travel=Intro_Travel(elapsed);
    float call=runner.call>0?runner.call:2.16f;
    float gesture=Com_Clamp(0,1,(elapsed-call+.10f)/MAX(.25f,69/36.f+intro.delay-call+.20f));
    float h=height*.084f;
    float start=-1.22f*h/cls.glconfig.vidWidth;
    float x=start+(.5f+.0265f*height/cls.glconfig.vidWidth-start)*travel;
    if(!runner.ready || t>=69/36.f || h<1)return;
    view.rdflags=RDF_NOWORLDMODEL;
    view.time=(int)(elapsed*1000);
    // A small on-screen viewport keeps the live layer close to its optical
    // axis even on ultrawide displays. Preserve the unclipped screen anchor
    // while the viewport is pinned to the left edge (including negative x).
    const float pixelX=x*cls.glconfig.vidWidth;
    view.width=MIN(cls.glconfig.vidWidth,(int)ceilf(4*h));
    view.height=cls.glconfig.vidHeight;
    view.x=(int)Com_Clamp(0,cls.glconfig.vidWidth-view.width,pixelX-.5f*view.width);
    // Stay inside the 2048-unit far plane even on tall and narrow windows.
    view.fov_y=atan2f(32*view.height,1250.f*h)*360/M_PI;
    view.fov_x=atan2f(tanf(DEG2RAD(view.fov_y)*.5f)*view.width,view.height)*360/M_PI;
    AxisClear(view.viewaxis);
    re.ClearScene();
    angles[1]-=12*sinf(gesture*M_PI);
    AnglesToAxis(angles,runner.legs.axis);
    VectorSet(runner.legs.origin,1250.f,
              (view.x+.5f*view.width-pixelX)*64/h,24-.1255f*height*64/h);
    Intro_Animate(&runner.legs,RUN_FORWARD,travel*RUN_CYCLES,qtrue);
    Intro_Animate(&runner.torso,gesture<=0?RUN_STAND:RUN_GESTURE,gesture,qfalse);
    Intro_Attach(&runner.torso,&runner.legs,"tag_torso");
    Intro_Attach(&runner.head,&runner.torso,"tag_head");
    Intro_Attach(&runner.gun,&runner.torso,"tag_weapon");
    for(int j=0;j<4;j++){
        e[j]->renderfx=RF_LIGHTING_ORIGIN|RF_NOSHADOW;
        memset(e[j]->shaderRGBA,255,4);
        VectorCopy(e[j]->origin,e[j]->oldorigin);
        VectorCopy(runner.legs.origin,e[j]->lightingOrigin);
        re.AddRefEntityToScene(e[j]);
    }
    VectorCopy(runner.legs.origin,light);
    light[0]-=76;light[1]+=46;light[2]+=62;
    re.AddLightToScene(light,344,1,.92f,.83f);
    light[0]+=120;light[1]-=98;
    re.AddLightToScene(light,310,1,.24f,.075f);
    R_SubmitLegacyView(&re,&view);
}
