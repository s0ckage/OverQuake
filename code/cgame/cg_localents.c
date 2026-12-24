/*
===========================================================================
Copyright (C) 1999-2005 Id Software, Inc.

This file is part of Quake III Arena source code.

Quake III Arena source code is free software; you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

Quake III Arena source code is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Quake III Arena source code; if not, write to the Free Software
Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
===========================================================================
*/
#include "cg_local.h"

#define MAX_LOCAL_ENTITIES 768
localEntity_t cg_localEntities[MAX_LOCAL_ENTITIES];
localEntity_t cg_activeLocalEntities;
localEntity_t* cg_freeLocalEntities;

void CG_InitLocalEntities(void) {
    int i;

    CG_ClearGibPoses();
    OQ_ResetGibs();
    memset(cg_localEntities, 0, sizeof(cg_localEntities));
    cg_activeLocalEntities.next = &cg_activeLocalEntities;
    cg_activeLocalEntities.prev = &cg_activeLocalEntities;
    cg_freeLocalEntities = cg_localEntities;
    for (i = 0; i < MAX_LOCAL_ENTITIES - 1; i++) {
        cg_localEntities[i].next = &cg_localEntities[i + 1];
    }
}

void CG_FreeLocalEntity(localEntity_t* le) {
    if (!le->prev) {
        CG_Error("CG_FreeLocalEntity: not active");
    }

    le->prev->next = le->next;
    le->next->prev = le->prev;

    le->next = cg_freeLocalEntities;
    cg_freeLocalEntities = le;
}

localEntity_t* CG_AllocLocalEntity(void) {
    localEntity_t* le;

    if (!cg_freeLocalEntities) {
        CG_FreeLocalEntity(cg_activeLocalEntities.prev);
    }

    le = cg_freeLocalEntities;
    cg_freeLocalEntities = cg_freeLocalEntities->next;

    memset(le, 0, sizeof(*le));

    le->next = cg_activeLocalEntities.next;
    le->prev = &cg_activeLocalEntities;
    cg_activeLocalEntities.next->prev = le;
    cg_activeLocalEntities.next = le;
    return le;
}

void CG_FragmentBounceMark(localEntity_t* le, trace_t* trace) {
    int radius;

    if (le->leMarkType == LEMT_BURN) {
        radius = 8 + (rand() & 15);
        CG_ImpactMark(cgs.media.burnMarkShader, trace->endpos, trace->plane.normal, random() * 360,
                      1, 1, 1, 1, qtrue, radius, qfalse);
    }

    le->leMarkType = LEMT_NONE;
}

void CG_ReflectVelocity(localEntity_t* le, trace_t* trace) {
    vec3_t velocity;
    float dot;
    int hitTime;

    hitTime = cg.time - cg.frametime + cg.frametime * trace->fraction;
    BG_EvaluateTrajectoryDelta(&le->pos, hitTime, velocity);
    dot = DotProduct(velocity, trace->plane.normal);
    VectorMA(velocity, -2 * dot, trace->plane.normal, le->pos.trDelta);

    VectorScale(le->pos.trDelta, le->bounceFactor, le->pos.trDelta);

    VectorCopy(trace->endpos, le->pos.trBase);
    le->pos.trTime = cg.time;

    if (trace->allsolid ||
        (trace->plane.normal[2] > 0 &&
         (le->pos.trDelta[2] < 40 || le->pos.trDelta[2] < -cg.frametime * le->pos.trDelta[2]))) {
        le->pos.trType = TR_STATIONARY;
    } else {
    }
}

// Both shell models have their long axis along local Z. Put local Y
// against the contact plane, preserving the last tangential direction.
static void CG_RestCasing(localEntity_t *le, const trace_t *hit) {
    refEntity_t *ref = &le->refEntity;
    vec3_t mins, maxs;
    VectorCopy(hit->plane.normal, ref->axis[1]);
    if (VectorNormalize(ref->axis[1]) < 0.001f)
        VectorSet(ref->axis[1], 0, 0, 1);
    CrossProduct(ref->axis[1], ref->axis[2], ref->axis[0]);
    if (VectorNormalize(ref->axis[0]) < 0.001f)
        PerpendicularVector(ref->axis[0], ref->axis[1]);
    CrossProduct(ref->axis[0], ref->axis[1], ref->axis[2]);
    trap_R_ModelBounds(ref->hModel, mins, maxs);
    VectorMA(hit->endpos, 0.015625f - mins[1], ref->axis[1], ref->origin);
    VectorCopy(ref->origin, ref->oldorigin);
    VectorCopy(ref->origin, le->pos.trBase);
    le->leFlags &= ~LEF_TUMBLE;
}

void CG_AddFragment(localEntity_t* le) {
    vec3_t newOrigin;
    trace_t trace;

    if (le->leFlags & LEF_WALL_SPARK) {
        float fade = Com_Clamp(0, 1, (le->endTime - cg.time) * le->lifeRate);
        for (int i = 0; i < 3; ++i)
            le->refEntity.shaderRGBA[i] = (byte)(le->color[i] * fade);
        if (le->pos.trType == TR_STATIONARY) {
            trap_R_AddRefEntityToScene(&le->refEntity);
            return;
        }
    }
    if ((le->leFlags & LEF_CASING) && le->pos.trType == TR_STATIONARY) {
        trap_R_AddRefEntityToScene(&le->refEntity);
        return;
    }
    if (le->pos.trType == TR_STATIONARY) {
        int t;
        float oldZ;

        t = le->endTime - cg.time;
        if (t < SINK_TIME) {
            VectorCopy(le->refEntity.origin, le->refEntity.lightingOrigin);
            le->refEntity.renderfx |= RF_LIGHTING_ORIGIN;
            oldZ = le->refEntity.origin[2];
            le->refEntity.origin[2] -= 16 * (1.0 - (float)t / SINK_TIME);
            trap_R_AddRefEntityToScene(&le->refEntity);
            le->refEntity.origin[2] = oldZ;
        } else {
            trap_R_AddRefEntityToScene(&le->refEntity);
        }

        return;
    }

    BG_EvaluateTrajectory(&le->pos, cg.time, newOrigin);

    CG_Trace(&trace, le->refEntity.origin, NULL, NULL, newOrigin, -1, CONTENTS_SOLID);
    if (trace.fraction == 1.0) {
        VectorCopy(newOrigin, le->refEntity.origin);

        if (le->leFlags & LEF_TUMBLE) {
            vec3_t angles;

            BG_EvaluateTrajectory(&le->angles, cg.time, angles);
            AnglesToAxis(angles, le->refEntity.axis);
        }

        trap_R_AddRefEntityToScene(&le->refEntity);

        if (le->leMarkType == LEMT_ICE) {
            CG_IceTrail(le);
        }

        return;
    }

    if (CG_PointContents(trace.endpos, 0) & CONTENTS_NODROP) {
        CG_FreeLocalEntity(le);
        return;
    }

    CG_FragmentBounceMark(le, &trace);

    le->leBounceSoundType = LEBS_NONE;

    CG_ReflectVelocity(le, &trace);
    if ((le->leFlags & LEF_CASING) && le->pos.trType == TR_STATIONARY)
        CG_RestCasing(le, &trace);
    if (le->leFlags & LEF_WALL_SPARK) {
        if (trace.allsolid || trace.startsolid || (trace.surfaceFlags & SURF_NOIMPACT)) {
            CG_FreeLocalEntity(le);
            return;
        }
        // Start the next trace on the visible side, including a resting spark.
        VectorMA(trace.endpos, 0.35f, trace.plane.normal, le->pos.trBase);
        VectorCopy(le->pos.trBase, le->refEntity.origin);
    }

    trap_R_AddRefEntityToScene(&le->refEntity);
}

void CG_AddFadeRGB(localEntity_t* le) {
    refEntity_t* re;
    float c;

    re = &le->refEntity;

    c = (le->endTime - cg.time) * le->lifeRate;
    c *= 0xff;

    re->shaderRGBA[0] = le->color[0] * c;
    re->shaderRGBA[1] = le->color[1] * c;
    re->shaderRGBA[2] = le->color[2] * c;
    re->shaderRGBA[3] = le->color[3] * c;

    trap_R_AddRefEntityToScene(re);
}

static qboolean CG_SmokeNearView(refEntity_t* re) {
    vec3_t delta;
    float len, near;

    VectorSubtract(re->origin, cg.refdef.vieworg, delta);
    len = VectorLength(delta);
    if (len <= re->radius) {
        return qfalse;
    }
    if (len < 2.0f * re->radius) {
        near = (len - re->radius) / re->radius;
        re->shaderRGBA[3] = (byte)(re->shaderRGBA[3] * near);
    }
    return qtrue;
}

/* A rotating camera-facing square extends up to sqrt(2)*radius along
 * the projected contact normal. Compress and fade the mist as it reaches
 * the floor rather than letting the z buffer slice a straight line in it. */
static qboolean OQ_FitSpray(const localEntity_t *le, refEntity_t *re) {
    vec3_t delta;
    float opacity=1.0f;
    const blastSupport_t *s=&le->blast;
    VectorSubtract(re->origin,le->pos.trBase,delta);
    for (int i=0;i<s->count;++i) {
        const float *normal=s->normal[i];
        const float cosine=DotProduct(normal,cg.refdef.viewaxis[0]);
        const float extent=sqrtf(MAX(0.0f,2.0f*(1.0f-cosine*cosine)));
        const float dist=s->clearance[i]+DotProduct(normal,delta);
        if (dist <= -7.5f) return qfalse;
        float push=MIN(8.0f,MAX(0.0f,extent*re->radius+.5f-dist));
        VectorMA(re->origin,push,normal,re->origin);
        VectorMA(delta,push,normal,delta);
        if (extent>.0001f) re->radius=MIN(re->radius,(dist+push-.5f)/extent);
        float t=Com_Clamp(0,1,(dist+7.5f)/16.0f);
        opacity=MIN(opacity,t*t*(3-2*t));
    }
    re->shaderRGBA[3]=(byte)(re->shaderRGBA[3]*opacity);
    return re->radius>.25f && re->shaderRGBA[3]>0;
}

static void CG_AddMoveScaleFade(localEntity_t* le) {
    refEntity_t* re;
    float c;

    re = &le->refEntity;

    if (le->fadeInTime > le->startTime && cg.time < le->fadeInTime) {
        c = 1.0 - (float)(le->fadeInTime - cg.time) / (le->fadeInTime - le->startTime);
    } else {
        c = (le->endTime - cg.time) * le->lifeRate;
    }

    re->shaderRGBA[3] = 0xff * c * le->color[3];

    if (!(le->leFlags & LEF_PUFF_DONT_SCALE)) {
        re->radius = le->radius * (1.0 - c) + 8;
    }

    BG_EvaluateTrajectory(&le->pos, cg.time, re->origin);

    if (le->blast.count && !OQ_FitSpray(le,re)) return;
    if (!CG_SmokeNearView(re)) {
        return;
    }

    if(le->gibPoseToken)CG_DrawGibPose(le->gibPoseToken,re);
    else trap_R_AddRefEntityToScene(re);
}

static void CG_AddScaleFade(localEntity_t* le) {
    refEntity_t* re;
    float c;

    re = &le->refEntity;

    c = (le->endTime - cg.time) * le->lifeRate;

    re->shaderRGBA[3] = 0xff * c * le->color[3];
    re->radius = le->radius * (1.0 - c) + 8;

    if (!CG_SmokeNearView(re)) {
        return;
    }

    trap_R_AddRefEntityToScene(re);
}

static void CG_AddFallScaleFade(localEntity_t* le) {
    refEntity_t* re;
    float c;

    re = &le->refEntity;

    c = (le->endTime - cg.time) * le->lifeRate;

    re->shaderRGBA[3] = 0xff * c * le->color[3];

    VectorCopy(le->pos.trBase,re->origin);
    re->origin[2] = le->pos.trBase[2] - (1.0 - c) * le->pos.trDelta[2];

    if (le->leFlags & LEF_PUFF_DONT_SCALE_NOT_KIDDING_MAN) {
        re->radius = le->radius;
    } else {
        re->radius = le->radius * (1.0 - c) + 16;
    }

    if (le->blast.count && !OQ_FitSpray(le,re)) return;
    if (!CG_SmokeNearView(re)) {
        return;
    }

    trap_R_AddRefEntityToScene(re);
}

static void CG_AddExplosion(localEntity_t* ex) {
    refEntity_t* ent;

    ent = &ex->refEntity;

    trap_R_AddRefEntityToScene(ent);

    if (ex->light) {
        float light;

        light = (float)(cg.time - ex->startTime) / (ex->endTime - ex->startTime);
        if (light < 0.5) {
            light = 1.0;
        } else {
            light = 1.0 - (light - 0.5) * 2;
        }
        light = ex->light * light;
        CG_AddEffectLight(ent->origin, light, ex->lightColor[0], ex->lightColor[1], ex->lightColor[2]);
    }
}

/* Use the original impact offset for the whole animation. Depth testing
 * hides the part below the surface. Moving the centre made blasts float. */
static void CG_AddSpriteExplosion(localEntity_t* le) {
    refEntity_t re;
    float c;

    re = le->refEntity;

    c = (le->endTime - cg.time) / (float)(le->endTime - le->startTime);
    if (c > 1) {
        c = 1.0;
    }

    re.shaderRGBA[0] = 0xff;
    re.shaderRGBA[1] = 0xff;
    re.shaderRGBA[2] = 0xff;
    re.shaderRGBA[3] = 0xff * c * 0.33;

    re.reType = RT_SPRITE;
    re.radius = 42 * (1.0 - c) + 30;

    trap_R_AddRefEntityToScene(&re);

    if (le->light) {
        float light;

        light = (float)(cg.time - le->startTime) / (le->endTime - le->startTime);
        if (light < 0.5) {
            light = 1.0;
        } else {
            light = 1.0 - (light - 0.5) * 2;
        }
        light = le->light * light;
        CG_AddEffectLight(le->refEntity.origin, light, le->lightColor[0], le->lightColor[1], le->lightColor[2]);
    }
}

void CG_AddKamikaze(localEntity_t* le) {
    refEntity_t* re;
    refEntity_t shockwave;
    float c;
    vec3_t test, axis[3];
    int t;

    re = &le->refEntity;

    t = cg.time - le->startTime;
    VectorClear(test);
    AnglesToAxis(test, axis);

    if (t > KAMI_SHOCKWAVE_STARTTIME && t < KAMI_SHOCKWAVE_ENDTIME) {
        if (!(le->leFlags & LEF_SOUND1)) {
            trap_S_StartLocalSound(cgs.media.kamikazeExplodeSound, CHAN_AUTO);
            le->leFlags |= LEF_SOUND1;
        }
        memset(&shockwave, 0, sizeof(shockwave));
        shockwave.hModel = cgs.media.kamikazeShockWave;
        shockwave.reType = RT_MODEL;
        shockwave.shaderTime = re->shaderTime;
        VectorCopy(re->origin, shockwave.origin);

        c = (float)(t - KAMI_SHOCKWAVE_STARTTIME) / (float)(KAMI_SHOCKWAVE_ENDTIME - KAMI_SHOCKWAVE_STARTTIME);
        VectorScale(axis[0], c * KAMI_SHOCKWAVE_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[0]);
        VectorScale(axis[1], c * KAMI_SHOCKWAVE_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[1]);
        VectorScale(axis[2], c * KAMI_SHOCKWAVE_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[2]);
        shockwave.nonNormalizedAxes = qtrue;

        if (t > KAMI_SHOCKWAVEFADE_STARTTIME) {
            c = (float)(t - KAMI_SHOCKWAVEFADE_STARTTIME) / (float)(KAMI_SHOCKWAVE_ENDTIME - KAMI_SHOCKWAVEFADE_STARTTIME);
        } else {
            c = 0;
        }
        c *= 0xff;
        shockwave.shaderRGBA[0] = 0xff - c;
        shockwave.shaderRGBA[1] = 0xff - c;
        shockwave.shaderRGBA[2] = 0xff - c;
        shockwave.shaderRGBA[3] = 0xff - c;

        trap_R_AddRefEntityToScene(&shockwave);
    }

    if (t > KAMI_EXPLODE_STARTTIME && t < KAMI_IMPLODE_ENDTIME) {
        c = (le->endTime - cg.time) * le->lifeRate;
        c *= 0xff;
        re->shaderRGBA[0] = le->color[0] * c;
        re->shaderRGBA[1] = le->color[1] * c;
        re->shaderRGBA[2] = le->color[2] * c;
        re->shaderRGBA[3] = le->color[3] * c;

        if (t < KAMI_IMPLODE_STARTTIME) {
            c = (float)(t - KAMI_EXPLODE_STARTTIME) / (float)(KAMI_IMPLODE_STARTTIME - KAMI_EXPLODE_STARTTIME);
        } else {
            if (!(le->leFlags & LEF_SOUND2)) {
                trap_S_StartLocalSound(cgs.media.kamikazeImplodeSound, CHAN_AUTO);
                le->leFlags |= LEF_SOUND2;
            }
            c = (float)(KAMI_IMPLODE_ENDTIME - t) / (float)(KAMI_IMPLODE_ENDTIME - KAMI_IMPLODE_STARTTIME);
        }
        VectorScale(axis[0], c * KAMI_BOOMSPHERE_MAXRADIUS / KAMI_BOOMSPHEREMODEL_RADIUS, re->axis[0]);
        VectorScale(axis[1], c * KAMI_BOOMSPHERE_MAXRADIUS / KAMI_BOOMSPHEREMODEL_RADIUS, re->axis[1]);
        VectorScale(axis[2], c * KAMI_BOOMSPHERE_MAXRADIUS / KAMI_BOOMSPHEREMODEL_RADIUS, re->axis[2]);
        re->nonNormalizedAxes = qtrue;

        trap_R_AddRefEntityToScene(re);
        CG_AddEffectLight(re->origin, c * 1000.0, 1.0, 1.0, c);
    }

    if (t > KAMI_SHOCKWAVE2_STARTTIME && t < KAMI_SHOCKWAVE2_ENDTIME) {
        if (le->angles.trBase[0] == 0 &&
            le->angles.trBase[1] == 0 &&
            le->angles.trBase[2] == 0) {
            le->angles.trBase[0] = random() * 360;
            le->angles.trBase[1] = random() * 360;
            le->angles.trBase[2] = random() * 360;
        }
        memset(&shockwave, 0, sizeof(shockwave));
        shockwave.hModel = cgs.media.kamikazeShockWave;
        shockwave.reType = RT_MODEL;
        shockwave.shaderTime = re->shaderTime;
        VectorCopy(re->origin, shockwave.origin);

        test[0] = le->angles.trBase[0];
        test[1] = le->angles.trBase[1];
        test[2] = le->angles.trBase[2];
        AnglesToAxis(test, axis);

        c = (float)(t - KAMI_SHOCKWAVE2_STARTTIME) / (float)(KAMI_SHOCKWAVE2_ENDTIME - KAMI_SHOCKWAVE2_STARTTIME);
        VectorScale(axis[0], c * KAMI_SHOCKWAVE2_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[0]);
        VectorScale(axis[1], c * KAMI_SHOCKWAVE2_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[1]);
        VectorScale(axis[2], c * KAMI_SHOCKWAVE2_MAXRADIUS / KAMI_SHOCKWAVEMODEL_RADIUS, shockwave.axis[2]);
        shockwave.nonNormalizedAxes = qtrue;

        if (t > KAMI_SHOCKWAVE2FADE_STARTTIME) {
            c = (float)(t - KAMI_SHOCKWAVE2FADE_STARTTIME) / (float)(KAMI_SHOCKWAVE2_ENDTIME - KAMI_SHOCKWAVE2FADE_STARTTIME);
        } else {
            c = 0;
        }
        c *= 0xff;
        shockwave.shaderRGBA[0] = 0xff - c;
        shockwave.shaderRGBA[1] = 0xff - c;
        shockwave.shaderRGBA[2] = 0xff - c;
        shockwave.shaderRGBA[3] = 0xff - c;

        trap_R_AddRefEntityToScene(&shockwave);
    }
}

void CG_AddInvulnerabilityImpact(localEntity_t* le) {
    trap_R_AddRefEntityToScene(&le->refEntity);
}

void CG_AddInvulnerabilityJuiced(localEntity_t* le) {
    int t;

    t = cg.time - le->startTime;
    if (t > 3000) {
        le->refEntity.axis[0][0] = (float)1.0 + 0.3 * (t - 3000) / 2000;
        le->refEntity.axis[1][1] = (float)1.0 + 0.3 * (t - 3000) / 2000;
        le->refEntity.axis[2][2] = (float)0.7 + 0.3 * (2000 - (t - 3000)) / 2000;
    }
    if (t > 5000) {
        le->endTime = 0;
        CG_GibPlayer(le->refEntity.origin, NULL);
    } else {
        trap_R_AddRefEntityToScene(&le->refEntity);
    }
}

void CG_AddRefEntity(localEntity_t* le) {
    if (le->endTime < cg.time) {
        CG_FreeLocalEntity(le);
        return;
    }
    trap_R_AddRefEntityToScene(&le->refEntity);
}

#define NUMBER_SIZE 8

void CG_AddScorePlum(localEntity_t* le) {
    refEntity_t* re;
    vec3_t origin, delta, dir, vec, up = {0, 0, 1};
    float c, len;
    int i, score, digits[10], numdigits, negative;

    re = &le->refEntity;

    c = (le->endTime - cg.time) * le->lifeRate;

    score = le->radius;
    if (score < 0) {
        re->shaderRGBA[0] = 0xff;
        re->shaderRGBA[1] = 0x11;
        re->shaderRGBA[2] = 0x11;
    } else {
        re->shaderRGBA[0] = 0xff;
        re->shaderRGBA[1] = 0xff;
        re->shaderRGBA[2] = 0xff;
        if (score >= 50) {
            re->shaderRGBA[1] = 0;
        } else if (score >= 20) {
            re->shaderRGBA[0] = re->shaderRGBA[1] = 0;
        } else if (score >= 10) {
            re->shaderRGBA[2] = 0;
        } else if (score >= 2) {
            re->shaderRGBA[0] = re->shaderRGBA[2] = 0;
        }
    }
    if (c < 0.25)
        re->shaderRGBA[3] = 0xff * 4 * c;
    else
        re->shaderRGBA[3] = 0xff;

    re->radius = NUMBER_SIZE / 2;

    VectorCopy(le->pos.trBase, origin);
    origin[2] += 110 - c * 100;

    VectorSubtract(cg.refdef.vieworg, origin, dir);
    CrossProduct(dir, up, vec);
    VectorNormalize(vec);

    VectorMA(origin, -10 + 20 * sin(c * 2 * M_PI), vec, origin);

    VectorSubtract(origin, cg.refdef.vieworg, delta);
    len = VectorLength(delta);
    if (len < 20) {
        CG_FreeLocalEntity(le);
        return;
    }

    negative = qfalse;
    if (score < 0) {
        negative = qtrue;
        score = -score;
    }

    for (numdigits = 0; !(numdigits && !score); numdigits++) {
        digits[numdigits] = score % 10;
        score = score / 10;
    }

    if (negative) {
        digits[numdigits] = 10;
        numdigits++;
    }

    for (i = 0; i < numdigits; i++) {
        VectorMA(origin, (float)(((float)numdigits / 2) - i) * NUMBER_SIZE, vec, re->origin);
        re->customShader = cgs.media.numberShaders[digits[numdigits - 1 - i]];
        trap_R_AddRefEntityToScene(re);
    }
}

void CG_AddLocalEntities(void) {
    localEntity_t *le, *next;

    OQ_DrawGibs();
    le = cg_activeLocalEntities.prev;
    for (; le != &cg_activeLocalEntities; le = next) {
        next = le->prev;

        if (cg.time >= le->endTime) {
            CG_FreeLocalEntity(le);
            continue;
        }
        switch (le->leType) {
            default:
                CG_Error("Bad leType: %i", le->leType);
                break;

            case LE_MARK:
                break;

            case LE_SPRITE_EXPLOSION:
                CG_AddSpriteExplosion(le);
                break;

            case LE_EXPLOSION:
                CG_AddExplosion(le);
                break;

            case LE_FRAGMENT:
                CG_AddFragment(le);
                break;

            case LE_MOVE_SCALE_FADE:
                CG_AddMoveScaleFade(le);
                break;

            case LE_FADE_RGB:
                CG_AddFadeRGB(le);
                break;

            case LE_FALL_SCALE_FADE:
                CG_AddFallScaleFade(le);
                break;

            case LE_SCALE_FADE:
                CG_AddScaleFade(le);
                break;

            case LE_SCOREPLUM:
                CG_AddScorePlum(le);
                break;

            case LE_KAMIKAZE:
                CG_AddKamikaze(le);
                break;

            case LE_INVULIMPACT:
                CG_AddInvulnerabilityImpact(le);
                break;

            case LE_INVULJUICED:
                CG_AddInvulnerabilityJuiced(le);
                break;

            case LE_SHOWREFENTITY:
                CG_AddRefEntity(le);
                break;
        }
    }
}
