// SPDX-License-Identifier: GPL-2.0-or-later
// Site timing and drop budgets from OpenVampArena ova_rx09210_ceiling_bleed.inc.
#define OVA_CEILING_BLEEDS 32
#define OVA_CEILING_BLEED_TIME 40000
typedef struct {
    vec3_t origin,origins[3];int sources;
    int siteNext[3],siteEnd[3],siteCount[3];
    int started,count;float radius;const markPoly_t *parent;
    unsigned int generation,seed;
} ovaCeilingBleed_t;
static ovaCeilingBleed_t ovaCeilingBleeds[OVA_CEILING_BLEEDS];
static int ovaCeilingSlot;
static int ovaCeilingBirthTime,ovaCeilingBirths;
static void OVA_ResetCeilingBleed(void) {
    memset(ovaCeilingBleeds,0,sizeof(ovaCeilingBleeds));
    ovaCeilingSlot=0;
    ovaCeilingBirthTime=ovaCeilingBirths=0;
}

/* Equivalent half-width from the admitted polygon area. ImpactMark scales
 * the requested art radius, and BSP clipping can shrink it again. Count sites
 * from the real parent, never its unscaled request; no extra world traces. */
static float OVA_CeilingParentRadius(const markPoly_t *parent){
    vec3_t a,b,cross,area;int i;VectorClear(area);
    for(i=1;i<parent->poly.numVerts-1;i++){
        VectorSubtract(parent->verts[i].xyz,parent->verts[0].xyz,a);
        VectorSubtract(parent->verts[i+1].xyz,parent->verts[0].xyz,b);
        CrossProduct(a,b,cross);VectorAdd(area,cross,area);
    }
    return .5f*sqrt(.5f*VectorLength(area));
}
void OQ_CeilingStain(const markPoly_t *parent,const vec3_t normal){
    int i,sites;
    vec3_t center={0};
    float radius=OVA_CeilingParentRadius(parent);
    if(!enabled.integer || !cg_blood.integer || !OVA_GS(FOUNTAINS) ||
       !OVA_GS(PARTICLES) || radius<2 || !parent->stainSerial)return;
    // Use convex combinations of the clipped polygon. Stay inside the dense
    // central portion of the decal without sampling a texture at runtime.
    for(i=0;i<parent->poly.numVerts;i++)VectorAdd(center,parent->verts[i].xyz,center);
    VectorScale(center,1.f/parent->poly.numVerts,center);
    VectorMA(center,3,normal,center);
    if(CG_PointContents(center,-1)&(CONTENTS_WATER|CONTENTS_NODROP))return;
    ovaCeilingBleed_t *emitter=&ovaCeilingBleeds[ovaCeilingSlot++%OVA_CEILING_BLEEDS];
    emitter->parent=parent;
    emitter->generation=parent->stainSerial;
    emitter->seed=parent->stainSerial*2654435761u+(unsigned)cg.time;
    sites=radius>=16?3:radius>=8?2:1;
    emitter->sources=sites;
    VectorCopy(center,emitter->origins[0]);
    for(i=1;i<sites;i++){
        vec3_t dest;
        int j=(i-1)*parent->poly.numVerts/2;
        VectorMA(parent->verts[j].xyz,3,normal,dest);
        VectorScale(center,.72f,emitter->origins[i]);
        VectorMA(emitter->origins[i],.28f,dest,emitter->origins[i]);
    }
    if(OVA_GS(DEBUG))CG_Printf("OQ ceiling sites=%i radius=%.1f\n",sites,radius);
    emitter->started=cg.time ? cg.time : 1;
    emitter->radius=MAX(1.0f,MIN(48.0f,radius));emitter->count=0;
    for(i=0;i<emitter->sources;i++) {
        emitter->seed=emitter->seed*1664525u+1013904223u;
        emitter->siteNext[i]=cg.time+(sites==1?370:135)+(emitter->seed%(i?1051u:521u));
        emitter->siteEnd[i]=cg.time+22000+(emitter->seed%18001);
        emitter->siteCount[i]=0;
    }
}

/* A thin film sheds mostly small beads. Size and delay use separate
 * samples from the stain, so they stay stable across views and frames. */
static float OVA_DripRadius(unsigned int bits,int age) {
    float u=(bits>>8&255u)*(1.0f/255.0f);
    return (.72f+1.04f*u*u)*Com_Clamp(.73f,1.0f,1.0f-age*.000012f);
}

static void OVA_UpdateCeilingBleed(void) {
    int i;
    if(ovaCeilingBirthTime!=cg.time){ovaCeilingBirthTime=cg.time;ovaCeilingBirths=0;}
    if(!cg_addMarks.integer || !cg_impactMarkTime.integer || !OVA_GS(FOUNTAINS) || !OVA_GS(MAX_DECALS) || OVA_GS(PARTICLES)<=0){OVA_ResetCeilingBleed();return;}
    for (i=0;i<OVA_CEILING_BLEEDS;i++) {
        ovaCeilingBleed_t *emitter=&ovaCeilingBleeds[i];
        int age,remaining,source=-1,site,active=0,gap;
        unsigned int sample;
        vec3_t velocity;
        if(!emitter->started)continue;
        if(emitter->parent->stainSerial!=emitter->generation) {emitter->started=0;emitter->parent=NULL;continue;}
        age=cg.time-emitter->started;remaining=OVA_CEILING_BLEED_TIME-age;
        if(remaining<=0 || emitter->count>=48 || age<0) {
            emitter->started=0;emitter->parent=NULL;continue;
        }
        if(ovaCeilingBirths>=4)continue;
        /* Independently scheduled sites, not one shared round-robin clock.
         * Retain a late reserve: 6 fresh, 6 fading and 4 late drops per site.
         * Deadlines advance from now, never catch up after a stalled frame. */
        for(site=0;site<emitter->sources;site++) {
            if(cg.time>=emitter->siteEnd[site] || emitter->siteCount[site]>=16)continue;
            active=1;
            if(cg.time>=emitter->siteNext[site] &&
               (source<0 || emitter->siteNext[site]<emitter->siteNext[source]))source=site;
        }
        if(!active){emitter->started=0;emitter->parent=NULL;continue;}
        if(source<0)continue;
        emitter->seed=emitter->seed*1664525u+1013904223u;sample=emitter->seed;
        if(age<3000) {
            if(emitter->siteCount[source]>=6){emitter->siteNext[source]=emitter->started+3000+(sample%701);continue;}
            gap=240+(sample%631);
        }else if(age<14000) {
            if(emitter->siteCount[source]>=12){emitter->siteNext[source]=emitter->started+14000+(sample%2801);continue;}
            gap=790+(sample%2061);
        }else gap=1800+(sample%4201);
        /* A small stain gives occasional isolated drops. Large dense pools
         * drip earlier and retain their own independently timed outlets. */
        gap=(int)(gap*Com_Clamp(.82f,1.65f,1.6f-emitter->radius*.018f));
        if(emitter->sources==1 && gap<900)gap=900+((sample>>8)%781);
        emitter->seed=emitter->seed*1664525u+1013904223u;
        sample=emitter->seed;
        emitter->siteNext[source]=cg.time+gap;
        VectorCopy(emitter->origins[source],emitter->origin);
        if(!OVA_GS(MAX_PARTICLES) || (CG_PointContents(emitter->origin,-1)&CONTENTS_WATER))continue;
        VectorSet(velocity,((int)(sample>>16&15)-7)*.32f,
                  ((int)(sample>>20&15)-7)*.32f,-6.f-(sample>>24&15));
        OQ_Drop(emitter->origin,velocity,OVA_DripRadius(sample,age),qtrue);
        emitter->count++;emitter->siteCount[source]++;ovaCeilingBirths++;
        if(OVA_GS(DEBUG))CG_Printf("OQ ceiling drip age=%i site=%i\n",age,source);
    }
}
