/* Local presentation only. Defaults/bounds are shared with the native fixtures. */
#ifndef OVA_LIVE_GORE_SETTINGS
#define OVA_LIVE_GORE_SETTINGS
/* Shared by local motion and repeated-contact feedback. */
#define OVA_GORE_REST_NORMAL_SPEED 40.0f
#define OVA_GORE_BLOOD_PARTICLE_SETTING(X) X(PARTICLES,cg_goreBloodParticles,28,0,64)
#define OVA_GORE_SETTINGS(X) \
 X(DEBUG,cg_goreDebug,0,0,1) \
 X(INHERIT,cg_gibsInheritPlayerVelocity,1,0,2) \
 X(KNOCKBACK,cg_gibsKnockback,1,0,3) \
 X(EXTRA_KB,cg_gibsExtraKnockback,100,0,500) \
 X(PIECES_KB,cg_gibsPiecesFromKnockback,0,0,3) \
 X(LINEAR_KB,cg_gibsLinearVelocityFromKnockback,1,0,3) \
 X(EXPLOSION,cg_gibsVelocityFromExplosionFraction,0.5,0,1) \
 X(EXPLOSION_OFFSET,cg_gibsExplosionDistanceOffset,-3,-16,16) \
 X(RANDOM_KB,cg_gibsRandomVelocityFromKnockback,0.5,0,2) \
 X(VERTICAL_KB,cg_gibsVerticalVelocityFromKnockback,0.2,0,1) \
 X(RANDOM_EXTRA,cg_gibsExtraRandomVelocity,100,0,500) \
 X(VERTICAL_EXTRA,cg_gibsExtraVerticalVelocity,50,0,300) \
 X(STOP,cg_gibsPlayerSpeedFromKnockback,-0.25,-1,0) \
 X(STOP_MAX,cg_gibsPlayerSpeedFromKnockbackMaxFraction,-0.5,-1,0) \
 X(BOUNCE,cg_gibsBounceFactor,0.4,0,0.9) \
 X(BOUNCE_RANDOM,cg_gibsBounceFactorRandomness,0.5,0,1) \
 X(ROTATION,cg_gibsRotationFactor,1,0,3) \
 X(TRAIL_MS,cg_gibsBloodTrailPeriod,150,25,1000) \
 X(COUNT,cg_goreGibCount,5,0,32) \
 X(DURATION,cg_gibsDuration,10000,1000,30000) \
 OVA_GORE_BLOOD_PARTICLE_SETTING(X) \
 X(FOUNTAINS,cg_goreFountains,1,0,1) \
 X(POOLS,cg_gorePools,1,0,1) \
 X(MAX_GIBS,cg_goreMaxGibs,256,0,256) \
 X(MAX_PARTICLES,cg_goreMaxParticles,192,0,192) \
 X(MAX_DECALS,cg_goreMaxDecals,8192,0,8192) \
 X(DECAL_MS,cg_goreDecalTime,180000,1000,180000) \
 X(SUBSTEPS,cg_goreCollisionSubsteps,8,2,16) \
 X(LOD,cg_goreLodDistance,2048,256,8192)
#endif
