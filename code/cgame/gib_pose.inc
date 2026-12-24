// SPDX-License-Identifier: GPL-2.0-or-later
// Capture only transforms already interpolated by CG_Player. Pose bindings
// are short-lived rendering data, never inputs to a trajectory or hit test.
typedef struct {
    int valid,time,teleport;
    qhandle_t legsModel;
    vec3_t legs,feetSide,head,velocity;
    refEntity_t torso;
} gibLastPose_t;
typedef struct {
    unsigned serial;
    int time;
    vec3_t offset,drift;
    float scale;
    byte tint[3];
} gibDrawPose_t;
static gibLastPose_t gibLast[MAX_CLIENTS];
static gibDrawPose_t gibDraw[256];
static unsigned gibSerial;
static int gibPoseEnabled;
static gibLastPose_t *gibSource;
static float gibWidth,gibDrop,gibSize;
static vec3_t gibHand;

void CG_ClearGibPoses(void) {
    vmCvar_t opt;
    char active[16];
    trap_Cvar_Register(&opt,"cg_gibTransition","1",CVAR_ARCHIVE);
    trap_Cvar_VariableStringBuffer("r_legacyParticles",active,sizeof(active));
    gibPoseEnabled=opt.integer && atoi(active)>0;
    trap_Cvar_VariableStringBuffer("cl_renderer",active,sizeof(active));
    if(Q_stricmp(active,"vulkan"))gibPoseEnabled=0;
    memset(gibLast,0,sizeof(gibLast));
    memset(gibDraw,0,sizeof(gibDraw));
    gibSerial=0;
    gibSource=NULL;
}
void CG_ForgetGibPose(int id) {
    if(id>=0 && id<MAX_CLIENTS)gibLast[id].valid=0;
}
void CG_RecordGibPose(const centity_t *cent,const refEntity_t *legs,
                      const refEntity_t *torso,const refEntity_t *head) {
    int id=cent->currentState.number;
    gibLastPose_t *p;
    if(!gibPoseEnabled || id<0 || id>=MAX_CLIENTS || id!=cent->currentState.clientNum ||
       (cent->currentState.eFlags&(EF_DEAD|EF_NODRAW)) || !legs->hModel || !torso->hModel || !head->hModel)return;
    p=&gibLast[id];
    p->valid=1;p->time=cg.time;p->teleport=cent->currentState.eFlags&EF_TELEPORT_BIT;
    p->legsModel=legs->hModel;
    VectorCopy(legs->origin,p->legs);
    VectorCopy(legs->axis[1],p->feetSide);
    VectorCopy(head->origin,p->head);
    VectorCopy(cent->currentState.pos.trDelta,p->velocity);
    p->torso=*torso;
}
static void CG_StartGibPose(int id,const vec3_t center) {
    gibLastPose_t *p;
    vec3_t lo,hi,d;
    refEntity_t attachment;
    char debug[8];
    gibSource=NULL;
    if(!gibPoseEnabled || id<0 || id>=MAX_CLIENTS)return;
    p=&gibLast[id];
    if(!p->valid)return;
    p->valid=0;
    if(cg.time<p->time || (unsigned)cg.time-(unsigned)p->time>150u ||
       p->teleport!=(cg_entities[id].currentState.eFlags&EF_TELEPORT_BIT))return;
    VectorSubtract(p->legs,center,d);
    if(DotProduct(d,d)>48*48)return;
    VectorSubtract(p->head,p->legs,d);
    if(!(DotProduct(d,d)>36 && DotProduct(d,d)<72*72))return;
    trap_R_ModelBounds(p->legsModel,lo,hi);
    gibDrop=Com_Clamp(12,24,-lo[2]);
    trap_R_ModelBounds(p->torso.hModel,lo,hi);
    gibWidth=Com_Clamp(6,13,.36f*(hi[1]-lo[1]));
    gibSize=Com_Clamp(.83f,1.12f,(VectorLength(d)+gibDrop+gibWidth)/55.f);
    memset(&attachment,0,sizeof(attachment));
    CG_PositionEntityOnTag(&attachment,&p->torso,p->torso.hModel,"tag_weapon");
    VectorSubtract(attachment.origin,p->torso.origin,gibHand);
    if(!(DotProduct(gibHand,gibHand)<36*36))VectorClear(gibHand);
    gibSource=p;
    trap_Cvar_VariableStringBuffer("cg_goreDebug",debug,sizeof(debug));
    if(atoi(debug))CG_Printf("Gib pose %d age %d frame %d scale %.2f\n",id,cg.time-p->time,p->torso.frame,gibSize);
}
static unsigned CG_LinkGibPose(int slot,int index,const vec3_t start,const vec3_t velocity) {
    gibLastPose_t *p=gibSource;
    gibDrawPose_t *b;
    vec3_t target,delta;
    trace_t trace;
    float side=(index&1)?1.f:-1.f,dist;
    int i;
    if(!p)return 0;
    /* The simulation uses AngleVectors right, the rendered basis uses left.
     * Project the actual launch point onto the animated lateral axis so the
     * short blend never swaps limbs across the body's centre line. */
    if(slot==2 || slot==3 || slot==5 || slot==8) {
        const float *axis=(slot==2 || slot==3)?p->torso.axis[1]:p->feetSide;
        float lateral;
        VectorSubtract(start,p->legs,delta);
        lateral=DotProduct(delta,axis);
        if(lateral>1.f || lateral< -1.f)side=lateral>0.f?1.f:-1.f;
    }
    VectorSubtract(p->head,p->torso.origin,delta);
    if(slot==0 || slot==6 || slot==7) {
        VectorMA(p->head,(slot==6?4.f:1.5f)*gibSize,p->torso.axis[2],target);
    } else if(slot==5 || slot==8) {
        VectorMA(p->legs,side*.45f*gibWidth,p->feetSide,target);
        target[2]-=gibDrop*(slot==8?.85f:.43f);
    } else if(slot==2 || slot==3) {
        VectorMA(p->torso.origin,.62f,delta,target);
        VectorMA(target,side*.82f*gibWidth,p->torso.axis[1],target);
        if(slot==3) {
            VectorMA(p->torso.origin,.64f,gibHand,target);
            VectorMA(target,side*.24f*gibWidth,p->torso.axis[1],target);
        }
    } else VectorMA(p->torso.origin,slot==4?.08f:.32f,delta,target);
    VectorSubtract(target,start,delta);
    dist=VectorLength(delta);
    if(!(dist<64.f))return 0;
    if(dist>19.f)VectorScale(delta,19.f/dist,delta);
    VectorAdd(start,delta,target);
    CG_Trace(&trace,start,NULL,NULL,target,-1,CONTENTS_SOLID);
    if(trace.startsolid || trace.allsolid)return 0;
    ++gibSerial;
    if(!gibSerial)++gibSerial;
    b=&gibDraw[gibSerial&255];
    b->serial=gibSerial;b->time=cg.time;
    VectorScale(delta,trace.fraction,b->offset);
    VectorSubtract(p->velocity,velocity,b->drift);
    dist=VectorLength(b->drift);
    if(dist>200.f)VectorScale(b->drift,200.f/dist,b->drift);
    b->scale=gibSize;
    for(i=0;i<3;i++)b->tint[i]=p->torso.shaderRGBA[i];
    return b->serial;
}
void CG_DrawGibPose(unsigned token,const refEntity_t *physical) {
    const gibDrawPose_t *b=&gibDraw[token&255];
    int age,i;
    float t,w,scale;
    refEntity_t visual;
    if(!token || b->serial!=token || cg.time<b->time || (unsigned)cg.time-(unsigned)b->time>=96u) {
        trap_R_AddRefEntityToScene(physical);
        return;
    }
    age=cg.time-b->time;
    t=age/96.f;
    w=(1.f-t)*(1.f-t)*(1.f+2.f*t);
    visual=*physical;
    VectorMA(physical->origin,w,b->offset,visual.origin);
    VectorMA(visual.origin,.001f*age*w*(1.f-t),b->drift,visual.origin);
    VectorCopy(visual.origin,visual.oldorigin);
    scale=1.f+w*(b->scale-1.f);
    if(visual.reType==RT_SPRITE)visual.radius*=scale;
    else for(i=0;i<3;i++) {
        VectorScale(physical->axis[i],scale,visual.axis[i]);
        if(physical->shaderRGBA[i] && b->tint[i])
            visual.shaderRGBA[i]=(byte)(physical->shaderRGBA[i]*(1.f-.13f*w*(1.f-b->tint[i]/255.f)));
    }
    trap_R_AddRefEntityToScene(&visual);
}
