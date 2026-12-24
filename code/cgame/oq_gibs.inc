// SPDX-License-Identifier: GPL-2.0-or-later
// Client-side QL presentation adapter for OpenVampArena's BetterGibs.
#include "ova_settings.h"
#ifndef MIN
#define MIN(a,b) ((a)<(b)?(a):(b))
#endif
#ifndef MAX
#define MAX(a,b) ((a)>(b)?(a):(b))
#endif
#define OQ_DECLARE(k,n,v,lo,hi) static vmCvar_t setting_##k;
OVA_GORE_SETTINGS(OQ_DECLARE)
#define OVA_GS(k) setting_##k.value
static unsigned int ovaSpawnSeed;
static qboolean ovaSpawnEvent;
static float OVA_SpawnRandom(void){
    ovaSpawnSeed=ovaSpawnSeed*1664525U+1013904223U;
    return (float)(ovaSpawnSeed>>8)*(1.f/16777216.f);
}
#include "ova_launch.inc"
#include "ova_gib_response.h"
typedef enum { OQ_AIR, OQ_SLIDE, OQ_REST, OQ_STUCK } oqMotion_t;
typedef struct {
    oqMotion_t state;
    unsigned gibPoseToken;
    int born,last,until,trail,slot,hits,drip,detach,contact;
    qboolean mini,adhered,dripping,rebounded;
    int released,variant,stamps,nextStamp;
    float travel,slip,roundness,lever;
    vec3_t spans;
    vec3_t normal,point,axle;
    float roll,tilt;
    float bounce,radius;
    vec3_t p,v,angles,spin,scale;
} oqPiece_t;
static oqPiece_t chunks[256],drops[192];
static int OQ_PieceExpiry(void) {
    return cg.warmup ? cg.time+OQ_WARMUP_STAIN_MS : 0x7fffffff;
}
static oqPiece_t *OQ_FreeChunk(int cap);
static int nextChunk,nextDrop,lastBurst,lastSound,oqVictim=-1;
static int previousContact[6];
static int plumeStart,plumeCount;
static int oqStamp[MAX_GENTITIES],oqSeedTime;
static qboolean oqCorpse,available;
void OQ_GibEvent(const vec3_t p,const vec3_t dir,const vec3_t inherited,int stamp,int entity,qboolean corpse){
    if(!available)return;
    if((unsigned)entity<MAX_GENTITIES){
        if(stamp>0 && oqStamp[entity]==stamp)return;
        oqStamp[entity]=stamp;
    }
    oqVictim=corpse?-1:entity;
    oqSeedTime=stamp;oqCorpse=corpse;
    OQ_Gib(p,dir,inherited);
    oqCorpse=qfalse;oqSeedTime=0;oqVictim=-1;
}
#include "oq_gib_support.inc"
static qhandle_t part[9],spray,dropShader,stain[8],twoToneShader;
static sfxHandle_t sounds[6][3];
static vmCvar_t enabled,quantity,physical,audible;

void OQ_InitGibs(void) {
    static const char *models[]={"head","torso","arm","hand","lungs","leg","heart","skull","foot"};
    static const char *soundNames[]={"explode","heavy","light","stick","drip","detach"};
    int i,j;
    trap_Cvar_Register(&enabled,"cg_gore","1",CVAR_ARCHIVE);
    trap_Cvar_Register(&physical,"cg_gibs","1",CVAR_ARCHIVE);
    trap_Cvar_Register(&quantity,"cg_gibQuantity","2",CVAR_ARCHIVE);
    trap_Cvar_Register(&audible,"cg_goreSounds","1",CVAR_ARCHIVE);
#define OQ_REGISTER(k,n,v,lo,hi) trap_Cvar_Register(&setting_##k,#n,#v,CVAR_ARCHIVE);
    OVA_GORE_SETTINGS(OQ_REGISTER)
    available=qfalse;
    memset(ovaGibMeshes,0,sizeof(ovaGibMeshes));
    for(i=0;i<9;i++){
        part[i]=OVA_RegisterGibModel(va("models/ova_gore/animated/%s.md3",models[i]));
        if(!part[i]){CG_Printf("OQ: OVA gore media unavailable, skipping gib effects\n");return;}
    }
    for(i=0;i<6;i++) for(j=0;j<3;j++)
        sounds[i][j]=trap_S_RegisterSound(va("sound/ova_gore/%s_0%d.wav",soundNames[i],j+1),qfalse);
    for(i=0;i<8;i++)stain[i]=trap_R_RegisterShader(va("oq/stain%d",i));
    spray=trap_R_RegisterShader("gfx/ova_gore/blood/flesh_spray");
    twoToneShader=trap_R_RegisterShader("oq/twoToneFlesh");
    dropShader=trap_R_RegisterShader("gfx/ova_gore/blood/compact_drop");
    available=qtrue;
    if (OVA_GS(DEBUG)) CG_Printf("OQ: OVA gibs loaded (9 OVA meshes, continuous contact poses)\n");
}
// Measure the support pose once per spawn. Use the short/long axis
// ratio for tumbling and the centroid offset for the release torque.
static void OQ_Shape(oqPiece_t *g){
    const ovaGibMesh_t *mesh=&ovaGibMeshes[g->slot];
    vec3_t lo,hi,center={0,0,0};
    float wide,narrow;
    if(mesh->model!=part[g->slot] || mesh->frames!=32 || !mesh->vertices){
        VectorSet(g->spans,2*g->radius,2*g->radius,1.4f*g->radius);
        g->roundness=.7f;g->lever=0;return;
    }
    ClearBounds(lo,hi);
    for(int i=0;i<mesh->vertices;i++){
        vec3_t v;
        for(int j=0;j<3;j++)v[j]=mesh->points[31][i][j]*MD3_XYZ_SCALE*g->scale[j];
        AddPointToBounds(v,lo,hi);
        VectorAdd(center,v,center);
    }
    VectorSubtract(hi,lo,g->spans);
    wide=MAX(g->spans[0],g->spans[1]);
    narrow=MIN(g->spans[0],g->spans[1]);
    g->roundness=Com_Clamp(0,1,(narrow+.55f*g->spans[2])/MAX(1,1.35f*wide));
    g->lever=Com_Clamp(-1,1,4*(center[0]/mesh->vertices-.5f*(lo[0]+hi[0]))/MAX(1,wide));
}
static float OQ_Mass(const oqPiece_t *g);
static void OQ_Drop(const vec3_t p,const vec3_t vel,float size,qboolean dripping);
#include "oq_ceiling.inc"
void OQ_ResetGibs(void){
    OVA_ResetCeilingBleed();
    memset(oqStamp,0,sizeof(oqStamp));
    memset(chunks,0,sizeof(chunks));memset(drops,0,sizeof(drops));
    lastSound=lastBurst=-1000;nextChunk=nextDrop=plumeStart=plumeCount=0;
}
static void OQ_UpdateGibs(void) {
    trap_Cvar_Update(&enabled);trap_Cvar_Update(&quantity);trap_Cvar_Update(&physical);trap_Cvar_Update(&audible);
#define OQ_UPDATE(k,n,v,lo,hi) trap_Cvar_Update(&setting_##k); setting_##k.value=Com_Clamp(lo,hi,setting_##k.value);
    OVA_GORE_SETTINGS(OQ_UPDATE)
}
static void OQ_Sound(const vec3_t p,int kind){
    int choice;
    vec3_t pos;
    if(!audible.integer || (kind && cg.time-lastSound<60))return;
    /* Variation must not advance the deterministic debris RNG. */
    choice=(unsigned)(cg.time+kind)%3;
    if(previousContact[kind]==choice)choice=(choice+1)%3;
    if(!sounds[kind][choice])return;
    if(kind)lastSound=cg.time;
    previousContact[kind]=choice;
    VectorCopy(p,pos);
    trap_S_StartSound(pos,ENTITYNUM_WORLD,CHAN_AUTO,sounds[kind][choice]);
}
qboolean OQ_IsStain(qhandle_t shader){
    int i;
    if(available && shader)for(i=0;i<8;i++)if(shader==stain[i])return qtrue;
    return 0;
}
int OQ_StainLimit(void){return (int)OVA_GS(MAX_DECALS);}
/* Use the same alpha-blended spray as the central burst. Cap work even
 * when a full group lands together, and keep the centre inside water. */
static void OQ_WaterCloud(const vec3_t p,const vec3_t velocity,float size){
    vec3_t drift,end;
    float speed;
    if(!spray || OVA_GS(PARTICLES)<=0 || !cg_blood.integer ||
       DistanceSquared(p,cg.refdef.vieworg)>OVA_GS(LOD)*OVA_GS(LOD))return;
    if(cg.time<plumeStart || cg.time-plumeStart>=150){plumeCount=0;plumeStart=cg.time;}
    if(plumeCount>=8 || !(CG_PointContents(p,-1)&CONTENTS_WATER))return;
    ++plumeCount;
    VectorScale(velocity,.06f,drift);drift[2]+=4;
    speed=VectorLength(drift);if(speed>25)VectorScale(drift,25/speed,drift);
    VectorMA(p,1.72f,drift,end);
    if(!(CG_PointContents(end,-1)&CONTENTS_WATER))VectorClear(drift);
    CG_SmokePuff(p,drift,Com_Clamp(4,21,size),1,1,1,.32f,1720,cg.time,0,0,spray);
}
static void OQ_Spot(const vec3_t p,const vec3_t normal,float size){
    if(OVA_GS(MAX_DECALS)<1)return;
    int shape=1+(int)(6*OVA_SpawnRandom());
    if(normal[2]>.7f && size>=27)shape=OVA_SpawnRandom()<.5f?0:7;
    CG_ImpactMark(stain[shape],p,normal,360*OVA_SpawnRandom(),.49f,.073f,.078f,.89f,qtrue,size,qfalse);

}
/* A falling bead stretches along its projected velocity, not the
 * screen's Y axis. Use one textured quad even at full speed. */
static void OQ_DrawDrip(const oqPiece_t *g,float fade){
    static const float corner[4][2]={{1,1},{1,-1},{-1,-1},{-1,1}};
    polyVert_t v[4];
    vec3_t axis,side;
    const float *forward=cg.refdef.viewaxis[0];
    float speed,t;
    int i,tone=g->born&31;
    VectorMA(g->v,-DotProduct(g->v,forward),forward,axis);
    speed=VectorNormalize(axis);
    if(speed<1)VectorCopy(cg.refdef.viewaxis[2],axis);
    CrossProduct(forward,axis,side);
    t=Com_Clamp(0,1,(speed-20.f)/180.f);
    VectorScale(axis,g->radius*(1.f+.52f*t),axis);
    VectorScale(side,g->radius*(1.f-.22f*t),side);
    for(i=0;i<4;i++){
        VectorMA(g->p,corner[i][0],side,v[i].xyz);
        VectorMA(v[i].xyz,corner[i][1],axis,v[i].xyz);
        v[i].st[0]=(i<2)==((tone&1)!=0)?0:1;
        v[i].st[1]=i==0 || i==3?0:1;
        v[i].modulate[0]=97+(tone*3)/4;
        v[i].modulate[1]=22;v[i].modulate[2]=28;
        v[i].modulate[3]=(byte)((209+tone)*fade);
    }
    trap_R_AddPolyToScene(dropShader,4,v);
}
static void OQ_Drop(const vec3_t p,const vec3_t vel,float size,qboolean dripping){
    int cap=(int)OVA_GS(MAX_PARTICLES);
    oqPiece_t *g;
    if(!cap)return;
    if(CG_PointContents(p,-1)&CONTENTS_WATER){OQ_WaterCloud(p,vel,size+5);return;}
    g=&drops[nextDrop++%cap];memset(g,0,sizeof(*g));
    g->born=g->last=cg.time;g->until=cg.time+(dripping?5500:1500);g->dripping=dripping;
    VectorCopy(p,g->p);VectorCopy(vel,g->v);g->radius=size;g->slot=-1;
}
/* Event order is not guaranteed. Inspect this snapshot only on an actual
 * gib, with no wait for the obituary. Do not guess from the current gun. */
static int OQ_BurstMod(int id) {
    int i;
    if(id<0 || id>=MAX_CLIENTS || !cg.snap)return MOD_UNKNOWN;
    if(cg.bloodEvent[id].death && abs(cg.bloodEvent[id].death-1-cg.snap->serverTime)<=125)
        return cg.bloodEvent[id].mod;
    for(i=0;i<cg.snap->numEntities;i++) {
        const entityState_t *s=&cg.snap->entities[i];
        if(s->otherEntityNum==id && (s->eType==ET_EVENTS+EV_OBITUARY ||
           (s->event & ~EV_EVENT_BITS)==EV_OBITUARY))return s->eventParm;
    }
    return MOD_UNKNOWN;
}
/* Visual intensity only. QL does not transmit OVA's exact energy. */
static float OQ_BurstStrength(int mod) {
    switch(mod){
    case MOD_ROCKET:case MOD_GRENADE:case MOD_BFG:return 305;
    case MOD_GRENADE_SPLASH:case MOD_ROCKET_SPLASH:case MOD_BFG_SPLASH:return 245;
    case MOD_SHOTGUN:return 258;
    case MOD_RAILGUN:case MOD_RAILGUN_HEADSHOT:return 285;
    case MOD_LIGHTNING:case MOD_MACHINEGUN:case MOD_CHAINGUN:return 112;
    case MOD_PLASMA:case MOD_PLASMA_SPLASH:case MOD_HMG:return 145;
    default:return 195;
    }
}
void OQ_Gib(const vec3_t p,const vec3_t dir,const vec3_t inherited) {
    int i,j,count,order[9],cap,particles;
    vec3_t aim={0,0,1},post;
    float impulse,total=0;
    int mod;
    vec3_t momentum={0,0,0};
    oqPiece_t *burst[48];
    if(!available)return;
    OQ_UpdateGibs();
    if(!enabled.integer || !cg_blood.integer)return;
    if(oqCorpse)CG_CorpseSpray(p);
    if(dir){VectorCopy(dir,aim);VectorNormalize(aim);}
    // A lateral strafe carries the burst without increasing the hit force.
    mod=OQ_BurstMod(oqVictim);
    impulse=oqCorpse?145:Com_Clamp(90,390,OQ_BurstStrength(mod)+.17f*DotProduct(inherited,aim));
    VectorMA(inherited,impulse,aim,post);
    ovaSpawnSeed=(unsigned)(oqSeedTime?oqSeedTime:cg.time)*2654435761u;
    for(i=0;i<3;i++)ovaSpawnSeed=ovaSpawnSeed*1664525u+(unsigned)(int)(p[i]*8);
    ovaSpawnEvent=qtrue;
    OVA_BetterPrepare(p,post,aim,impulse,vec3_origin,qfalse);
    if(oqVictim>=0 && oqVictim<MAX_CLIENTS)
        OVA_BurstPose(oqVictim,cg_entities[oqVictim].lerpAngles[YAW]);
    if(mod==MOD_SHOTGUN)ovaBetter.randomVelocity*=1.16f;
    if(mod==MOD_RAILGUN || mod==MOD_RAILGUN_HEADSHOT)ovaBetter.randomVelocity*=.79f;
    count=OVA_BetterPrimaryCount();
    // Keep custom counts and hard caps. Only boost the stock OVA preset.
    if(OVA_GS(COUNT)==5 && !OVA_GS(PIECES_KB)){
        if(quantity.integer<=0)count=5;
        else if(quantity.integer==1)count=7;
        else count+=3;
    }else if(quantity.integer<2){
        count=quantity.integer?(count+1)/2:MIN(4,count);
    }
    cap=(int)OVA_GS(MAX_GIBS);
    count=physical.integer?MIN(cap,count):0;
    for(i=0;i<9;i++)order[i]=i;
    for(i=8;i>0;i--){int slot=order[i];j=(int)(OVA_SpawnRandom()*(i+1));order[i]=order[j];order[j]=slot;}
    for(i=0;i<count;i++){
        oqPiece_t *g=OQ_FreeChunk(cap);
        float size;
        if(!g)break;
        memset(g,0,sizeof(*g));
        g->slot=order[i%9];g->born=g->last=cg.time;g->until=OQ_PieceExpiry();
        size=OVA_BetterPieceScale(g->scale,i==9);
        g->radius=Com_Clamp(1,8.4f,size*(g->slot<2?7:4));
        g->variant=nextChunk&7;
        for(j=0;j<3;j++){
            g->p[j]=p[j]+(2*OVA_SpawnRandom()-1)*(j==2?12:8);
            g->spin[j]=(2*OVA_SpawnRandom()-1)*540*OVA_GS(ROTATION);
            g->angles[j]=360*OVA_SpawnRandom();
        }
        if(g->slot==0 || g->slot==6 || g->slot==7){g->p[2]=p[2]+18;}
        else if(g->slot==2 || g->slot==3 || g->slot==5 || g->slot==8){
            float side=(i&1)?ovaBetter.shoulder:-ovaBetter.shoulder;
            VectorMA(p,side,ovaBetter.right,g->p);
            g->p[2]+=g->slot==8?-18:g->slot==5?-12:5;
        }
        if(oqCorpse)g->p[2]=p[2]+2+OVA_SpawnRandom()*5;
        OQ_Shape(g);
        OVA_BetterPieceVelocity(p,g->p,i,Com_Clamp(.66f,1.28f,1.35f-.09f*g->radius),g->v);
        burst[i]=g;
        float mass=OQ_Mass(g);
        VectorMA(momentum,mass,g->v,momentum);
        total+=mass;
        g->trail=cg.time+(int)(OVA_GS(TRAIL_MS)*OVA_SpawnRandom());
    }
    count=i; /* Allocation may stop early at the pool limit. */
    if(total>0){
        vec3_t correction;
        VectorMA(ovaBetter.velocity,ovaBetter.perPiece,ovaBetter.direction,correction);
        if(!oqCorpse)correction[2]+=ovaBetter.jump;
        VectorMA(correction,-1.f/total,momentum,correction);
        for(i=0;i<count;i++){
            oqPiece_t *g=burst[i];
            VectorAdd(g->v,correction,g->v);
            if(oqCorpse)g->v[2]=fabsf(g->v[2])*.72f+45;
        }
    }
    CG_StartGibPose(oqVictim,p);
    if(gibSource)for(i=0;i<count;i++)burst[i]->gibPoseToken=CG_LinkGibPose(burst[i]->slot,i,burst[i]->p,burst[i]->v);
    particles=(int)OVA_GS(PARTICLES);
    qboolean submerged=(CG_PointContents(p,-1)&CONTENTS_WATER)!=0;
    if(submerged && particles){
        OQ_WaterCloud(p,post,20);
        for(i=0;i<MIN(count,3);i++)OQ_WaterCloud(burst[i]->p,burst[i]->v,10);
    }
    for(i=0;!submerged && i<particles;i++){
        vec3_t vel;
        for(j=0;j<3;j++)vel[j]=ovaBetter.velocity[j]*.65f+aim[j]*impulse*.6f+(2*OVA_SpawnRandom()-1)*225;
        if(i<count){
            VectorScale(burst[i]->v,.82f,vel);
            for(j=0;j<3;j++)vel[j]+=(2*OVA_SpawnRandom()-1)*19;
        }else vel[2]+=95;
        OQ_Drop(p,vel,.9f+1.95f*OVA_SpawnRandom(),qfalse);
    }
    blastSupport_t mistFloor;
    if(!submerged && particles)OQ_SpraySupport(&mistFloor,p);
    for(i=0;!submerged && particles && i<2+2*Com_Clamp(0,2,quantity.integer);i++){
        vec3_t vel;
        for(j=0;j<3;j++)vel[j]=(2*OVA_SpawnRandom()-1)*90;
        if(i && count)VectorMA(vel,.29f,burst[(i-1)%count]->v,vel);
        localEntity_t *mist=CG_SmokePuff(p,vel,16+OVA_SpawnRandom()*13,1,1,1,.57f,380,cg.time,0,0,spray);
        if(gibSource && count)mist->gibPoseToken=CG_LinkGibPose(burst[i%count]->slot,i,p,vel);
        mist->blast=mistFloor;
    }
    gibSource=NULL;
    OQ_Sound(p,0);
    if(OVA_GS(DEBUG))CG_Printf("OQ GIB pieces=%i drops=%i impulse=%.1f body=%i\n",count,particles,impulse,oqCorpse);
    ovaSpawnEvent=qfalse;lastBurst=cg.time;
}
static void OQ_Tangent(vec3_t v,const vec3_t n) {
    float dot=DotProduct(v,n);
    VectorMA(v,-dot,n,v);
}
// Reuse the local OVA meshes at reduced scale. Every shot consumes the
// parent, including at the pool limit. Children cannot recursively split.
static oqPiece_t *OQ_FreeChunk(int cap) {
    int i,best=-1;
    float rank=-1;
    /* Prefer an unused slot, then a distant sleeping mini. Never evict a
     * moving piece to make room for another and never recycle a fresh child. */
    for(i=0;i<cap;i++){
        int idx=(nextChunk+i)%cap;
        oqPiece_t *g=&chunks[idx];
        float score;
        if(g->until<=cg.time){best=idx;break;}
        if(g->state!=OQ_REST || cg.time-g->born<1000)continue;
        score=Distance(g->p,cg.refdef.vieworg)+(g->mini?1024:0)+MIN(60,(cg.time-g->born)/1000);
        if(score>rank){best=idx;rank=score;}
    }
    if(best<0)return NULL;
    nextChunk=(best+1)%cap;
    return &chunks[best];
}
static void OQ_Split(oqPiece_t *g,const vec3_t dir,float strength) {
    oqPiece_t parent=*g;
    int i,j,cap=(int)OVA_GS(MAX_GIBS),count=0;
    vec3_t vel;
    g->until=0;
    if(!parent.mini && parent.radius>=2 && cap){
        int n=2+(quantity.integer>=2);
        for(i=0;i<n;i++){
            oqPiece_t *child=OQ_FreeChunk(cap);
            float k=.34f+.17f*OVA_SpawnRandom();
            if(!child)break;
            *child=parent;
            child->state=OQ_AIR;
            child->mini=qtrue;
            child->variant=(i+parent.variant+1)&7;
            child->released=child->rebounded=0;
            child->travel=0;
            child->adhered=qfalse;
            child->slot=(i+parent.slot+3)%9;
            child->born=child->last=cg.time;
            child->hits=child->detach=child->contact=0;
            child->roll=child->tilt=0;
            VectorClear(child->axle);
            child->until=OQ_PieceExpiry();
            child->stamps=child->nextStamp=0;
            child->trail=cg.time+130;
            child->radius=MAX(.7f,k*parent.radius);
            VectorScale(parent.scale,k,child->scale);
            OQ_Shape(child);
            for(j=0;j<3;j++){
                child->v[j]=parent.v[j]*.3f+strength*(dir[j]*.58f+OVA_SpawnRandom()-.5f);
                child->spin[j]=(OVA_SpawnRandom()-.5f)*1320*OVA_GS(ROTATION);
            }
            if(parent.state!=OQ_AIR){
                OQ_Tangent(child->v,parent.normal);
                float kick=strength*(.3f+.55f*OVA_SpawnRandom());
                VectorMA(child->v,kick,parent.normal,child->v);
            }else child->v[2]+=75;
            count++;
        }
    }
    for(i=0;i<4;i++){
        for(j=0;j<3;j++)vel[j]=dir[j]*60+130*(OVA_SpawnRandom()-.5f);
        OQ_Drop(parent.p,vel,1.25f,qfalse);
    }
    OQ_Sound(parent.p,2);
    lastBurst=cg.time;
    if(OVA_GS(DEBUG))CG_Printf("OQ GIB split children=%i terminal=%i\n",count,parent.mini);
}
static qboolean OQ_CanSplit(void) {
    return available && lastBurst>=0 && cg.time>=lastBurst && enabled.integer &&
           physical.integer && cg_blood.integer && OVA_GS(MAX_GIBS)>0;
}
void OQ_GibRay(const vec3_t start,const vec3_t end) {
    vec3_t ray;
    int i;
    float best;
    oqPiece_t *hit=NULL;
    if(!OQ_CanSplit())return;
    VectorSubtract(end,start,ray);
    best=VectorNormalize(ray);
    for(i=0;i<ARRAY_LEN(chunks);i++){
        oqPiece_t *g=&chunks[i];
        vec3_t delta;
        float d,r;
        if(g->until<=cg.time || cg.time-g->born<85)continue;
        VectorSubtract(g->p,start,delta);
        d=DotProduct(delta,ray);
        if(d<0 || d>best)continue;
        VectorMA(delta,-d,ray,delta);
        r=1.25f*g->radius+1;
        if(DotProduct(delta,delta)<=r*r){best=d;hit=g;}
    }
    if(hit)OQ_Split(hit,ray,180);
}
void OQ_GibBlast(const vec3_t origin,const vec3_t normal,float radius) {
    int i,budget=quantity.integer<1?3:8;
    vec3_t start;
    if(!OQ_CanSplit())return;
    VectorMA(origin,1,normal,start);
    for(i=0;i<ARRAY_LEN(chunks) && budget;i++){
        vec3_t delta;
        trace_t tr;
        float dist;
        oqPiece_t *g=&chunks[i];
        if(g->until<=cg.time || cg.time-g->born<85)continue;
        VectorSubtract(g->p,start,delta);
        if(DotProduct(delta,delta)>radius*radius)continue;
        CG_Trace(&tr,start,NULL,NULL,g->p,-1,CONTENTS_SOLID);
        if(tr.startsolid || tr.fraction<1)continue;
        dist=VectorNormalize(delta);
        OQ_Split(g,delta,125+175*(1-dist/radius));
        budget--;
    }
}

// OVA contact model adapted to QL's local event stream. Only client debris
// participates. No traces used for hit registration are changed.
static float OQ_HullDepth(const oqPiece_t *g) {
    return (g->slot<0?.16f:g->radius)*(fabsf(g->normal[0])+fabsf(g->normal[1])+fabsf(g->normal[2]))+.125f;
}
static void OQ_Contact(oqPiece_t *g,const trace_t *tr) {
    VectorCopy(tr->plane.normal,g->normal);
    VectorMA(tr->endpos,.125f,g->normal,g->p);
    VectorMA(g->p,-OQ_HullDepth(g),g->normal,g->point);
}
static void OQ_Release(oqPiece_t *g) {
    g->state=OQ_AIR;
    if(g->detach){
        g->released=g->last;
        // Continue from the wall orientation, including on inverted ceilings.
        vec3_t basis[3];
        AnglesToAxis(g->angles,basis);
        OQ_Tangent(basis[0],g->normal);
        if(VectorNormalize(basis[0])<.01f)PerpendicularVector(basis[0],g->normal);
        CrossProduct(g->normal,basis[0],basis[1]);
        vectoangles(basis[0],g->angles);
        g->angles[2]=atan2f(basis[1][2],g->normal[2])*57.29578f;
        VectorMA(g->v,28,g->normal,g->v);
        g->v[2]-=27;
        float side=g->spin[2]<0?-1.f:1.f;
        g->spin[0]=(.22f*g->spin[0]+105*(1+g->slip)*OVA_GS(ROTATION));
        g->spin[2]=(75*side+172*g->lever)*OVA_GS(ROTATION);
        g->detach=0;
        OQ_Sound(g->point,5);
        if(OVA_GS(DEBUG))CG_Printf("OQ GIB released z=%.2f\n",g->normal[2]);
    }
}
// Retain tangential momentum. A low normal speed alone cannot put a moving
// chunk to sleep. Use fixed time steps so friction is independent of FPS.
// From OVA_GoreRelativeMass, OVA_GoreReflect and OVA_GoreSlideVelocity.
static float OQ_Mass(const oqPiece_t *g){
    float k=MAX(1.5f,g->radius)/8;
    return Com_Clamp(.2f,64,k*k*k);
}
static float OQ_Friction(const oqPiece_t *g){return MIN(.70f,.35f+.025f*OQ_Mass(g));}
static qboolean OQ_Rolls(const oqPiece_t *g){return g->roundness>.67f && OVA_GS(ROTATION)>0;}
static void OQ_Hit(oqPiece_t *g,const trace_t *tr) {
    float speed, rebound;
    OQ_Contact(g,tr);
    speed=-DotProduct(g->v,g->normal);
    if(g->slot<0){
        if(speed>48 && !(tr->surfaceFlags&(SURF_SKY|SURF_NODRAW|SURF_NOMARKS))){
            OQ_Spot(g->point,g->normal,g->dripping?1.6f+g->radius*1.45f:4+g->radius*2.9f);
            if(speed>=(g->dripping?60:210))OQ_Sound(g->point,4);
        }
        g->until=0;
        return;
    }
    g->released=0;
    g->contact=g->last;
    g->travel=0;
    g->tilt=0;
    VectorClear(g->axle);
    vec3_t surface;
    VectorMA(g->point,1,g->normal,surface);
    qboolean wet=(CG_PointContents(surface,-1)&CONTENTS_WATER)!=0;
    if(++g->hits<=4 && speed>(wet?7:40) && !(tr->surfaceFlags&(SURF_SKY|SURF_NODRAW|SURF_NOMARKS))){
        float size=MIN(39.f,7+g->radius*2.9f+speed*.024f);
        OQ_Spot(g->point,g->normal,size/(1.f+.37f*(g->hits-1)));
        if(wet){
            vec3_t plume;
            VectorMA(g->v,speed,g->normal,plume);
            VectorScale(plume,.24f,plume);
            VectorMA(plume,86+MIN(94,speed*.4f),g->normal,plume);
            OQ_WaterCloud(surface,plume,6+g->radius);
        }
    }
    OQ_Tangent(g->v,g->normal);
    float shear=VectorLength(g->v);
    int hold=OVA_AdhesionTime(g->spans[0],g->spans[1],g->spans[2],OQ_Mass(g),
                              speed,shear,g->normal[2],&g->slip);
    if(hold && !g->adhered && g->normal[2]<.65f && tr->entityNum==ENTITYNUM_WORLD &&
       !(tr->surfaceFlags&(SURF_SKY|SURF_NODRAW|SURF_NOMARKS)) &&
       g->until-g->last>700){
        g->state=OQ_STUCK;
        g->adhered=qtrue;
        g->detach=g->last+(int)(hold*(.87f+.26f*OVA_SpawnRandom())/(1+.4f*fabsf(g->lever)));
        g->detach=MIN(g->until-580,g->detach);
        g->drip=g->last+210;
        VectorClear(g->v);
        OQ_Sound(g->point,3);
        if(OVA_GS(DEBUG))CG_Printf("OQ GIB stick z=%.2f hold=%i\n",g->normal[2],g->detach-g->last);
        return;
    }
    g->state=OQ_AIR;
    float mass=OQ_Mass(g),friction=OQ_Friction(g);
    float randomBounce=.5f*(OVA_SpawnRandom()+OVA_SpawnRandom());
    g->bounce=OVA_GS(BOUNCE)*(1-randomBounce*OVA_GS(BOUNCE_RANDOM));
    rebound=0;
    if(g->normal[2]<=.65f)rebound=MAX(0.f,speed)*g->bounce/(1+.12f*mass);
    else if(!g->rebounded && OQ_Rolls(g) && mass<1.5f && speed>240){
        rebound=MIN(90.f,speed*MIN(.23f,g->bounce*.4f));
        g->rebounded=qtrue;
    }
    if(g->normal[2]>.65f && rebound<OVA_GORE_REST_NORMAL_SPEED){
        VectorScale(g->v,OVA_TangentRetention(shear,speed,0,friction*(OQ_Rolls(g)?.48f:.91f)),g->v);
        VectorClear(g->spin);
        g->state=OQ_SLIDE;
        if(OVA_GS(DEBUG))CG_Printf("OQ GIB slide speed=%.1f\n",VectorLength(g->v));
    }else{
        VectorScale(g->v,OVA_TangentRetention(shear,speed,rebound,friction),g->v);
        VectorScale(g->spin,.56f,g->spin);
        VectorMA(g->v,rebound,g->normal,g->v);
    }
    if(speed>75)OQ_Sound(g->point,g->radius>3?1:2);
}
static void OQ_Supported(oqPiece_t *g,const vec3_t mins,const vec3_t maxs,float dt) {
    vec3_t dest,old,accel={0,0,-800},probe;
    trace_t tr;
    float speed;
    qboolean glued=g->state==OQ_STUCK;
    OQ_Tangent(accel,g->normal);
    if(glued){
        if(g->last>=g->detach){OQ_Release(g);return;}
        if(g->last>=g->drip && OVA_GS(FOUNTAINS)){
            if(g->normal[2]>-.65f)OQ_Drop(g->p,vec3_origin,1.75f,qtrue);
            g->drip=g->last+240+(int)(290*OVA_SpawnRandom());
        }
        float hold=.72f-.56f*g->slip;
        float distance=MIN(52.f,g->radius*4.5f*g->slip);
        float span=MAX(1,g->detach-g->contact);
        float age=g->last-g->contact;
        float a=Com_Clamp(0,1,((age-dt*1000)/span-hold)/(1-hold));
        float b=Com_Clamp(0,1,(age/span-hold)/(1-hold));
        VectorScale(accel,distance*(b*b*b-a*a*a)/(800*dt),g->v);
        VectorClear(accel);
    }
    VectorMA(g->v,dt,accel,g->v);
    speed=VectorLength(g->v);
    if(!glued && speed>0){
        float drag=800*OQ_Friction(g)*(OQ_Rolls(g)?.52f:.78f)*MAX(0.f,g->normal[2]);
        VectorScale(g->v,MAX(0.f,1-drag*dt/speed),g->v);
    }
    VectorCopy(g->p,old);
    VectorMA(old,dt,g->v,dest);
    CG_Trace(&tr,old,mins,maxs,dest,-1,CONTENTS_SOLID);
    if(tr.allsolid || tr.startsolid || (tr.surfaceFlags&SURF_SKY) ||
       (CG_PointContents(tr.endpos,-1)&CONTENTS_NODROP)){g->until=0;return;}
    if(tr.fraction<1){
        if(glued)OQ_Release(g);
        OQ_Hit(g,&tr);
        return;
    }
    VectorCopy(dest,g->p);
    VectorMA(dest,-1.25f,g->normal,probe);
    CG_Trace(&tr,dest,mins,maxs,probe,-1,CONTENTS_SOLID);
    if(tr.fraction>=1 || tr.startsolid || (glued?DotProduct(tr.plane.normal,g->normal)<.94f:tr.plane.normal[2]<.65f)){
        OQ_Release(g);return;
    }
    OQ_Contact(g,&tr);
    OQ_Tangent(g->v,g->normal);
    /* One stamp per supported sweep, independent of render frequency. */
    if(speed>28 && g->stamps<(g->mini?2:6) && tr.entityNum==ENTITYNUM_WORLD &&
       !(tr.surfaceFlags&(SURF_SKY|SURF_NODRAW|SURF_NOMARKS))){
        float spacing=MAX(18.f,12.f+2.f*g->radius)+3.f*g->stamps;
        g->travel+=Distance(old,g->p);
        if(g->travel>=spacing && g->last>=g->nextStamp){
            float strength=MIN(1.f,speed/260.f)/(1.f+.25f*g->stamps);
            OQ_Spot(g->point,g->normal,(1.6f+g->radius*.63f)*(.4f+strength));
            g->travel=0;g->nextStamp=g->last+85;g->stamps++;
        }
    }else g->travel=0;
    if(glued)return;
    if(speed>7){
        CrossProduct(g->v,g->normal,g->axle);
        VectorNormalize(g->axle);
    }
    // Rotation is driven by real travel about the lateral axle. Under low
    // momentum the shortest arc returns the support face to the surface.
    {
        float arc=Distance(old,g->p)*(OQ_Rolls(g)?.86f:.28f)*OVA_GS(ROTATION)/MAX(2.f,g->radius);
        float turn=MIN(17.4533f*dt,arc)*Com_Clamp(0,1,(speed-20)/60);
        g->roll+=turn;
        if(speed>42)g->tilt+=turn;
        else g->tilt=atan2f(sinf(g->tilt),cosf(g->tilt))*expf(-34*dt);
    }
    if(VectorLength(g->v)<20 && VectorLength(accel)<165 && fabsf(g->tilt)<.04f){
        // A corner of the swept box can still touch a step after the centre
        // has gone over the edge. Nudge past the lip instead of sleeping there.
        VectorMA(g->point,-1,g->normal,probe);
        CG_Trace(&tr,g->p,NULL,NULL,probe,-1,CONTENTS_SOLID);
        if(tr.fraction==1){
            VectorSet(g->v,cosf(g->angles[1]*.0174533f)*24,sinf(g->angles[1]*.0174533f)*24,0);
            OQ_Tangent(g->v,g->normal);
            return;
        }
        g->state=OQ_REST;
        VectorClear(g->v);
        if(OVA_GS(POOLS) && !(tr.surfaceFlags&(SURF_NODRAW|SURF_NOMARKS)))OQ_Spot(g->point,g->normal,11+g->radius*3.6f);
        if(OVA_GS(DEBUG))CG_Printf("OQ GIB rest age=%i roll=%.2f\n",g->last-g->born,g->roll);
    }
}
static void OQ_Physics(oqPiece_t *g) {
    vec3_t mins,maxs;
    float radius=g->slot<0?.16f:g->radius;
    int step=g->slot<0?12:8,steps=(int)OVA_GS(SUBSTEPS);
    VectorSet(maxs,radius,radius,radius);VectorScale(maxs,-1,mins);
    g->last=MAX(g->last,cg.time-step*steps);
    while(g->last+step<=cg.time && g->state!=OQ_REST && g->until>cg.time){
        float dt=step*.001f;
        int pass;
        g->last+=step;
        if(g->state!=OQ_AIR){
            OQ_Supported(g,mins,maxs,dt);
            continue;
        }
        // Finish the unused fraction of a bounce within the same tick.
        for(pass=0;pass<3 && dt>.00001f;pass++){
            trace_t tr;
            vec3_t dest;
            VectorMA(g->p,dt,g->v,dest);dest[2]-=400*dt*dt;
            CG_Trace(&tr,g->p,mins,maxs,dest,-1,CONTENTS_SOLID);
            if(tr.allsolid || tr.startsolid || (tr.surfaceFlags&SURF_SKY)){
                g->until=0;return;
            }
            g->v[2]-=800*dt*tr.fraction;
            VectorMA(g->angles,dt*tr.fraction,g->spin,g->angles);
            VectorCopy(tr.endpos,g->p);
            if(tr.fraction==1){
                if(CG_PointContents(g->p,-1)&CONTENTS_WATER){
                    if(g->slot<0){OQ_WaterCloud(g->p,g->v,6);g->until=0;return;}
                    float damp=1.f/(1.f+dt*4.f);
                    VectorScale(g->v,damp,g->v);VectorScale(g->spin,damp,g->spin);
                    if(g->last>=g->trail && g->last-g->born<2200){
                        OQ_WaterCloud(g->p,g->v,3+g->radius);
                        g->trail=g->last+MAX(225,(int)OVA_GS(TRAIL_MS));
                    }
                }
                break;
            }
            if(CG_PointContents(g->p,-1)&CONTENTS_NODROP){g->until=0;return;}
            OQ_Hit(g,&tr);
            if(g->state!=OQ_AIR || !g->until)break;
            dt*=1-tr.fraction;
        }
    }
    if(g->slot>=0 && g->until>cg.time && g->state==OQ_AIR && cg.time>g->trail && cg.time-g->born<1100 && OVA_GS(FOUNTAINS)){
        vec3_t vel;VectorScale(g->v,.28f,vel);
        vel[2]-=45;
        OQ_Drop(g->p,vel,1.2f+.65f*OVA_SpawnRandom(),qfalse);
        g->trail=cg.time+(int)(OVA_GS(TRAIL_MS)*(.66f+.5f*OVA_SpawnRandom()));
    }
}
// The MD3 contact animations use the same mesh from launch through release.
// OVA bands: flight 0..7, wall 8..15, peel 16..19, release 20..23, floor 24..31.
static void OQ_Frames(const oqPiece_t *g,refEntity_t *re){
    int age=MAX(0,cg.time-(g->contact?g->contact:g->born));
    int first=0,count=8,period=40;
    if(g->state==OQ_STUCK){
        first=8;period=30;
        int peel=MIN((g->detach-g->contact)/2,120+(int)(128*fabsf(g->lever))+g->variant*9);
        if(g->detach-cg.time<=peel){
            age=MAX(0,cg.time-g->detach+peel);
            first=15;count=5;period=MAX(1,peel/4);
        }
    }else if(g->state!=OQ_AIR){
        first=24;period=20;
    }else if(g->released){
        age=MAX(0,cg.time-g->released);
        first=19;count=5;
    }else if(age>=280)age=0;
    int index=MIN(age/period,count-1);
    re->oldframe=first+index;
    re->frame=first+MIN(count-1,index+1);
    re->backlerp=1-(age%period)/(float)period;
}
static void OQ_Pose(const oqPiece_t *g,refEntity_t *re,float fade){
    int i;
    AnglesToAxis(g->angles,re->axis);
    if(g->state!=OQ_AIR){
        float a=g->state==OQ_SLIDE?g->tilt:0;
        vec3_t lateral,up;
        if(DotProduct(g->axle,g->axle)>.5f)VectorCopy(g->axle,re->axis[0]);
        OQ_Tangent(re->axis[0],g->normal);
        if(VectorNormalize(re->axis[0])<.01f)PerpendicularVector(re->axis[0],g->normal);
        CrossProduct(g->normal,re->axis[0],lateral);
        VectorScale(g->normal,cosf(a),up);
        VectorMA(up,sinf(a),lateral,re->axis[2]);
        CrossProduct(re->axis[2],re->axis[0],re->axis[1]);
    }
    for(i=0;i<3;i++)VectorScale(re->axis[i],g->scale[i]*fade,re->axis[i]);
    // Preserve clearance as the piece peels away. Its scale is never used as
    // a substitute for compression, even on the last frame before release.
    if(g->state!=OQ_AIR || (g->released && cg.time-g->released<125)){
        float depth=OQ_Depth(g->slot,re,g->normal);
        float weight=g->state==OQ_AIR?Com_Clamp(0,1,1-(cg.time-g->released)/125.f):1;
        if(depth>0){
            VectorMA(g->p,(depth+.035f-OQ_HullDepth(g))*weight,g->normal,re->origin);
            VectorCopy(re->origin,re->oldorigin);
        }
    }
}

void OQ_DrawGibs(void){
    int i;
    qboolean live=qfalse;
    if(!available || lastBurst<0)return;
    if(cg.time<lastBurst){OQ_ResetGibs();return;}
    trap_Cvar_Update(&enabled);trap_Cvar_Update(&physical);
    if(!physical.integer)memset(chunks,0,sizeof(chunks));
    if(!cg_blood.integer || !enabled.integer){OQ_ResetGibs();return;}
    if(ovaCeilingSlot)OVA_UpdateCeilingBleed();
    for(i=0;i<448;i++){
        oqPiece_t *g=i<256?&chunks[i]:&drops[i-256];
        refEntity_t re={0};
        float fade=Com_Clamp(0,1,(g->until-cg.time)*.002f);
        if(g->until<=cg.time || g->born>cg.time)continue;
        if(g->state!=OQ_REST)OQ_Physics(g);
        if(g->until<=cg.time)continue;
        // A resting model is round state, even while off screen. Only short-lived
        // spray uses the particle distance. The renderer clips the model bounds.
        live=qtrue;
        {
            vec3_t delta;
            VectorSubtract(g->p,cg.refdef.vieworg,delta);
            if(DotProduct(delta,cg.refdef.viewaxis[0])< -64.f)continue;
            if(g->slot<0 && DotProduct(delta,delta)>OVA_GS(LOD)*OVA_GS(LOD))continue;
        }
        VectorCopy(g->p,re.origin);VectorCopy(g->p,re.oldorigin);
        memset(re.shaderRGBA,255,4);
        if(g->slot<0){
            if(Distance(g->p,cg.refdef.vieworg)<14)continue;
            if(g->dripping){OQ_DrawDrip(g,fade);continue;}
            /* Original spray tint, now supplied per vertex. */
            re.shaderRGBA[0]=140;re.shaderRGBA[1]=41;re.shaderRGBA[2]=56;
            re.reType=RT_SPRITE;re.radius=g->radius*fade*Com_Clamp(.55f,1,1-(cg.time-g->born)*.00048f);re.customShader=dropShader;
        }else{
            if(cg_twoToneGibs.integer && twoToneShader){
                re.customShader=twoToneShader;
                re.shaderRGBA[0]=63;
                re.shaderRGBA[1]=8;
                re.shaderRGBA[2]=7;
            }
            re.reType=RT_MODEL;re.hModel=part[g->slot];
            OQ_Frames(g,&re);
            re.nonNormalizedAxes=qtrue;
            OQ_Pose(g,&re,fade);
            if(g->gibPoseToken && !g->hits && g->state==OQ_AIR && cg.time-g->born<96) {
                CG_DrawGibPose(g->gibPoseToken,&re);
                continue;
            }
        }
        trap_R_AddRefEntityToScene(&re);
    }
    // Sleep only once the last piece, drop and possible drip source is gone.
    if(!live && (!ovaCeilingSlot || cg.time-lastBurst>=OVA_CEILING_BLEED_TIME))
        lastBurst=-1;
}
void OQ_GibPreview(void){
    vec3_t origin;
    if(!trap_Cvar_VariableValue("sv_running") || !trap_Cvar_VariableValue("sv_cheats"))return;
    VectorMA(cg.refdef.vieworg,128,cg.refdef.viewaxis[0],origin);
    if(!Q_stricmp(CG_Argv(1),"ceiling")){
        vec3_t end;
        trace_t tr;
        VectorCopy(origin,end);
        end[2]+=768;
        CG_Trace(&tr,origin,NULL,NULL,end,-1,CONTENTS_SOLID);
        if(tr.fraction<1 && !tr.startsolid && tr.entityNum==ENTITYNUM_WORLD &&
           tr.plane.normal[2]<-.65f && !(tr.surfaceFlags&(SURF_NODRAW|SURF_NOMARKS|SURF_SKY))){
            OQ_UpdateGibs();
            if(enabled.integer && cg_blood.integer){
                lastBurst=cg.time;
                OQ_Spot(tr.endpos,tr.plane.normal,30);
            }
        }else CG_Printf("OQ: no markable ceiling above preview point\n");
    }else if(!Q_stricmp(CG_Argv(1),"blast")){
        vec3_t up={0,0,1};
        OQ_GibBlast(origin,up,155);
    }else OQ_Gib(origin,cg.refdef.viewaxis[0],vec3_origin);
}
