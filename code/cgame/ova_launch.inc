/* Adapted from WofWca, quake3-better-gibs-mod ioq3 branch
 * 2b931e60a63a5f073b1357f9c8aa2ef24a2acb39, cg_effects.c CG_GibPlayer /
 * AddKnockbackVelocity. GPL-2.0 option. Copyright WofWca and ioquake3 authors.
 * OVA keeps its model selection, swept hulls, sticking, pools and round lifetime.
 * Formula changes: bounded settings/count, original impulse supplied as a float.
 * No projectile, damage, player knockback or movement calculation is changed. */
typedef struct {
    vec3_t velocity,direction,explosion,bloodOrigin;
    vec3_t forward,right;
    vec3_t axis,side,across;
    float knockback,randomVelocity,jump,perPiece;
    float largeScale,phase,shoulder;
    int pieces;
    qboolean radial;
} ovaBetterLaunch_t;
static ovaBetterLaunch_t ovaBetter;
static int ovaBetterPieceIndex,ovaBetterPieceSize;
static float OVA_BetterLargeScale(float impulse, int shellDamage) {
    /* A dense Shotgun hit can shred a weakened target with little applied
     * knockback. Use the damage of the entire shell for its silhouette. */
    float strength=MAX(impulse,4.0f*shellDamage);
    return 0.8f+0.2f*Com_Clamp(0,1,(strength-140.0f)/200.0f);
}
/* Use only registered cosmetic mesh bounds. The collision hull and weapon
 * damage are never derived from a player skin or its selected detail level. */
static void OVA_BurstPose(int id,float yaw) {
    vec3_t lo,hi,angles;
    qhandle_t model;
    VectorSet(angles,0,yaw,0);
    AngleVectors(angles,ovaBetter.forward,ovaBetter.right,NULL);
    if(id<0 || id>=MAX_CLIENTS)return;
    model=cgs.clientinfo[id].torsoModel;
    if(!model)return;
    trap_R_ModelBounds(model,lo,hi);
    if(hi[1]>lo[1])ovaBetter.shoulder=Com_Clamp(8,13,.38f*(hi[1]-lo[1]));
}
static void OVA_BetterPrepare(const vec3_t origin,const vec3_t postVelocity,
        const vec3_t direction,float originalKb,const vec3_t explosion,qboolean radial) {
    vec3_t before,toExplosion;float stop,speed,power,distance;
    VectorCopy(origin,ovaBetter.bloodOrigin);
    ovaBetter.shoulder=10;
    VectorSet(ovaBetter.forward,1,0,0);VectorSet(ovaBetter.right,0,1,0);
    /* Restore the 0.9.2.10 silhouette on hard hits. The authored axes still
     * drive both the mesh and swept hull. Sample the event's real impulse,
     * before the local launch cvars add their cosmetic knockback. */
    ovaBetter.largeScale=OVA_BetterLargeScale(originalKb,0);
    ovaBetter.knockback=OVA_GS(EXTRA_KB)+OVA_GS(KNOCKBACK)*MAX(0,originalKb);
    ovaBetter.randomVelocity=OVA_GS(RANDOM_EXTRA)+OVA_GS(RANDOM_KB)*ovaBetter.knockback;
    ovaBetter.jump=OVA_GS(VERTICAL_EXTRA)+OVA_GS(VERTICAL_KB)*ovaBetter.knockback;
    ovaBetter.pieces=MIN(48,(int)(OVA_GS(COUNT)*(1+OVA_GS(PIECES_KB)*MAX(0,ovaBetter.knockback-500)/1000)));
    VectorCopy(direction,ovaBetter.direction);
    /* All debris and droplets share one stable frame per impact. */
    VectorCopy(direction,ovaBetter.axis);
    if(!VectorNormalize(ovaBetter.axis))VectorSet(ovaBetter.axis,0,0,1);
    PerpendicularVector(ovaBetter.side,ovaBetter.axis);
    CrossProduct(ovaBetter.axis,ovaBetter.side,ovaBetter.across);
    VectorMA(postVelocity,-originalKb,direction,before);VectorCopy(before,ovaBetter.velocity);
    stop=-OVA_GS(STOP)*ovaBetter.knockback;
    if(VectorLengthSquared(direction)>0 && stop) {
        speed=VectorLength(before);power=stop>=speed || speed==0?1:stop/speed;
        power=MIN(power,-OVA_GS(STOP_MAX));VectorMA(ovaBetter.velocity,-power,before,ovaBetter.velocity);
    }
    VectorScale(ovaBetter.velocity,OVA_GS(INHERIT),ovaBetter.velocity);
    ovaBetter.perPiece=VectorLengthSquared(direction)>0?
        OVA_GS(LINEAR_KB)*ovaBetter.knockback:0;
    ovaBetter.radial=radial;
    if(radial) {
        VectorCopy(explosion,ovaBetter.explosion);VectorSubtract(explosion,origin,toExplosion);
        distance=VectorNormalize(toExplosion);
        if(distance+OVA_GS(EXPLOSION_OFFSET)<=0)VectorCopy(origin,ovaBetter.explosion);
        else VectorMA(explosion,OVA_GS(EXPLOSION_OFFSET),toExplosion,ovaBetter.explosion);
    }
}
/* Bounded mixed-size primary chunks in the fresh preset. Explicit legacy/custom
 * counts and knockback-dependent counts retain their selected behavior. */
static int OVA_BetterPrimaryCount(void) {
    int count=ovaBetter.pieces;
    ovaBetterPieceIndex=0;
    ovaBetter.phase=OVA_SpawnRandom()*6.2831853f;
    if(count==5 && OVA_GS(COUNT)==5 && OVA_GS(PIECES_KB)==0) {
        count=8+(OVA_SpawnRandom()>=0.5f)+(ovaBetter.radial!=0);
    }
    return count;
}
/* Redistribute the former approximate volume across fewer primary pieces.
 * Bounded anisotropic axes vary silhouettes without new MD3s or impulses.
 * Their product preserves this piece's volume; the swept hull uses real axes. */
static float OVA_BetterPieceScale(vec3_t scales,qboolean extraLarge) {
    float base=0.52f+OVA_SpawnRandom()*0.40f,stretch,width;
    ovaBetterPieceSize=1;
    if (ovaSpawnEvent) {
        int index=ovaBetterPieceIndex++;
        ovaBetterPieceSize=index==0 || extraLarge ? 2 : index<=3 ? 1 : 0;
        if (extraLarge) base*=.84f;
        if (ovaBetterPieceSize<2) base*=ovaBetterPieceSize==1?.68f:.46f;
    }
    /* Large primary pieces use the same axes for rendering and collision. */
    if (ovaSpawnEvent && ovaBetterPieceSize==2) base*=ovaBetter.largeScale;
    /* Model silhouettes already provide length/width variation. An additional
     * strong XY stretch made their contact-normal thickness look disc-like. */
    stretch=0.95f+OVA_SpawnRandom()*0.30f;
    width=0.9f+OVA_SpawnRandom()*0.20f;
    scales[0]=base*stretch;scales[1]=base*width;scales[2]=base/(stretch*width);
    return MAX(scales[0],MAX(scales[1],scales[2]));
}
/* Stratify the burst about the incoming impulse. Heavy pieces carry most
 * of the original motion, small fragments open out around them. */
static void OVA_BetterPieceVelocity(const vec3_t center,const vec3_t origin,
        int index,float response,vec3_t velocity) {
    vec3_t shot,radial,offset;
    float angle,radius,x,y,z;
    VectorCopy(ovaBetter.direction,shot);
    if(ovaBetter.radial) {
        VectorSubtract(origin,ovaBetter.explosion,radial);
        if(VectorNormalize(radial)>0) {
            VectorScale(shot,1.0f-OVA_GS(EXPLOSION),shot);
            VectorMA(shot,OVA_GS(EXPLOSION),radial,shot);
        }
    }
    angle=ovaBetter.phase+index*2.3999632f+(OVA_SpawnRandom()-.5f)*.53f;
    radius=ovaBetter.randomVelocity*response*(.63f+.49f*OVA_SpawnRandom());
    VectorMA(ovaBetter.velocity,ovaBetter.perPiece,shot,velocity);
    x=radius*cos(angle);
    y=radius*sin(angle);
    z=radius*(OVA_SpawnRandom()-.5f)*.78f;
    VectorMA(velocity,x,ovaBetter.side,velocity);
    VectorMA(velocity,y,ovaBetter.across,velocity);
    VectorMA(velocity,z,ovaBetter.axis,velocity);
    VectorSubtract(origin,center,offset);
    VectorMA(velocity,.019f*radius,offset,velocity);
    velocity[2]+=ovaBetter.jump*(.74f+.48f*response*OVA_SpawnRandom());
}
