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

markPoly_t cg_activeMarkPolys;
markPoly_t* cg_freeMarkPolys;
markPoly_t cg_markPolys[MAX_MARK_POLYS];
static int markTotal;
static unsigned int markSerial;

// A separate ring prevents transient weapon marks from evicting round blood.
// Only the newest configured sites are retained. The renderer gets a bounded
// set even when a long match has filled the entire ring.
#define OQ_STAIN_CAPACITY 8192
/* Projection fragments have separate capacities. Sustained LG fire must
 * never overwrite the last bullet holes or a ceiling drip parent. */
#define OQ_IMPACT_CAPACITY 4096
static markPoly_t impacts[OQ_IMPACT_CAPACITY];
static int impactCount,impactHead;
static markPoly_t *OQ_AllocImpact(void) {
    markPoly_t *m=&impacts[impactHead];
    impactHead=(impactHead+1)%OQ_IMPACT_CAPACITY;
    if(impactCount<OQ_IMPACT_CAPACITY)impactCount++;
    return m;
}
static markPoly_t bloodMarks[OQ_STAIN_CAPACITY];
static int bloodHead,bloodCount,bloodClock;
static qboolean bloodWarmup;

void OQ_ClearRoundGore(void){
    impactHead=impactCount=0;
    bloodHead=bloodCount=0;
    bloodClock=cg.time;
    bloodWarmup=cg.warmup!=0;
    memset(cg.muzzleBlood,0,sizeof(cg.muzzleBlood));
    memset(cg.bloodEvent,0,sizeof(cg.bloodEvent));
    OQ_ResetGibs();
}

static void OQ_DropOldestMark(void){
    int index=(bloodHead+OQ_STAIN_CAPACITY-bloodCount)%OQ_STAIN_CAPACITY;
    bloodMarks[index].stainSerial=0;
    --bloodCount;
}

static markPoly_t *OQ_AllocStain(void){
    markPoly_t *m=&bloodMarks[bloodHead];
    bloodHead=(bloodHead+1)%OQ_STAIN_CAPACITY;
    if(bloodCount<OQ_STAIN_CAPACITY)++bloodCount;
    if(++markSerial==0)++markSerial;
    m->stainSerial=markSerial;
    return m;
}

// A projected corner lies exactly on a BSP split and can be in a solid
// leaf. It cannot answer visibility for the whole fragment. Cache a sphere
// per ring slot and conservatively reject only off-screen fragments. Depth
// testing still occludes marks behind walls. No per-mark renderer queries.
typedef struct {
    vec3_t center;
    float radius;
} oqMarkBounds_t;

typedef struct {
    float sinX, cosX, sinY, cosY;
} oqMarkView_t;

static oqMarkBounds_t stainBounds[OQ_STAIN_CAPACITY];
static oqMarkBounds_t impactBounds[OQ_IMPACT_CAPACITY];

static void OQ_BoundMark(oqMarkBounds_t *bounds, const polyVert_t *verts, int count) {
    vec3_t mins, maxs, half;
    VectorCopy(verts[0].xyz, mins);
    VectorCopy(verts[0].xyz, maxs);
    for (int i = 1; i < count; ++i) {
        AddPointToBounds(verts[i].xyz, mins, maxs);
    }
    VectorAdd(mins, maxs, bounds->center);
    VectorScale(bounds->center, 0.5f, bounds->center);
    VectorSubtract(maxs, bounds->center, half);
    bounds->radius = VectorLength(half) + 1.0f;
}

static void OQ_MarkView(oqMarkView_t *view) {
    float x = DEG2RAD(cg.refdef.fov_x * 0.5f);
    float y = DEG2RAD(cg.refdef.fov_y * 0.5f);
    view->sinX = sinf(x);
    view->cosX = cosf(x);
    view->sinY = sinf(y);
    view->cosY = cosf(y);
}

static qboolean OQ_MarkInView(const oqMarkView_t *view, const oqMarkBounds_t *bounds) {
    vec3_t delta;
    float depth;
    VectorSubtract(bounds->center, cg.refdef.vieworg, delta);
    depth = DotProduct(delta, cg.refdef.viewaxis[0]);
    if (depth < -bounds->radius) return qfalse;
    if (fabsf(DotProduct(delta, cg.refdef.viewaxis[1])) * view->cosX >
        depth * view->sinX + bounds->radius) return qfalse;
    return fabsf(DotProduct(delta, cg.refdef.viewaxis[2])) * view->cosY <=
           depth * view->sinY + bounds->radius;
}

static void OQ_DrawStains(const oqMarkView_t *view){
    int limit=OQ_StainLimit(), vertices=0;
    if(!cg_blood.integer)return;
    while(bloodCount>0){
        int oldest=(bloodHead+OQ_STAIN_CAPACITY-bloodCount)%OQ_STAIN_CAPACITY;
        if(bloodCount<=limit && (!bloodWarmup || cg.time-bloodMarks[oldest].time<OQ_WARMUP_STAIN_MS))break;
        OQ_DropOldestMark();
    }
    for(int i=0;i<bloodCount;i++){
        int slot=(bloodHead+OQ_STAIN_CAPACITY-1-i)%OQ_STAIN_CAPACITY;
        markPoly_t *m=&bloodMarks[slot];
        if(!OQ_MarkInView(view,&stainBounds[slot]))continue;
        if(bloodWarmup){
            int left=OQ_WARMUP_STAIN_MS-(cg.time-m->time);
            if(left<1000)for(int j=0;j<m->poly.numVerts;j++)m->verts[j].modulate[3]=255*left/1000;
        }
        vertices+=m->poly.numVerts;
        if(vertices>12288)break;
        trap_R_AddPolyToScene(m->markShader,m->poly.numVerts,m->verts);
    }
}

void CG_InitMarkPolys(void) {
    int i;

    OQ_ClearRoundGore();
    memset(cg_markPolys, 0, sizeof(cg_markPolys));

    cg_activeMarkPolys.nextMark = &cg_activeMarkPolys;
    cg_activeMarkPolys.prevMark = &cg_activeMarkPolys;
    cg_freeMarkPolys = cg_markPolys;
    for (i = 0; i < MAX_MARK_POLYS - 1; i++) {
        cg_markPolys[i].nextMark = &cg_markPolys[i + 1];
    }
}

void CG_FreeMarkPoly(markPoly_t* le) {
    if (!le->prevMark || !le->nextMark) {
        CG_Error("CG_FreeLocalEntity: not active");
    }

    le->prevMark->nextMark = le->nextMark;
    le->nextMark->prevMark = le->prevMark;

    le->stainSerial = 0;
    le->nextMark = cg_freeMarkPolys;
    cg_freeMarkPolys = le;
}

markPoly_t* CG_AllocMark(void) {
    markPoly_t* le;
    int time;

    if (!cg_freeMarkPolys) {
        time = cg_activeMarkPolys.prevMark->time;
        while (cg_activeMarkPolys.prevMark && time == cg_activeMarkPolys.prevMark->time) {
            CG_FreeMarkPoly(cg_activeMarkPolys.prevMark);
        }
    }

    le = cg_freeMarkPolys;
    cg_freeMarkPolys = cg_freeMarkPolys->nextMark;

    memset(le, 0, sizeof(*le));

    le->nextMark = cg_activeMarkPolys.nextMark;
    le->prevMark = &cg_activeMarkPolys;
    cg_activeMarkPolys.nextMark->prevMark = le;
    cg_activeMarkPolys.nextMark = le;
    return le;
}

#define MAX_MARK_FRAGMENTS 128
#define MAX_MARK_POINTS 384
#include "cg_mark_support.h"

void CG_ImpactMark(qhandle_t markShader, const vec3_t origin, const vec3_t dir, float orientation, float red, float green, float blue, float alpha, qboolean alphaFade, float radius, qboolean temporary) {
    vec3_t axis[3];
    float texCoordScale, originalRadius;
    vec3_t originalPoints[4];
    byte colors[4];
    int i, j;
    int numFragments;
    markFragment_t markFragments[MAX_MARK_FRAGMENTS], *mf;
    vec3_t markPoints[MAX_MARK_POINTS];
    vec3_t projection, maskCenter;
    markPoly_t *parent = NULL;
    float bestArea = 0;
    qboolean blood = OQ_IsStain(markShader);
    qboolean permanent = markShader && (markShader==cgs.media.burnMarkShader ||
        markShader==cgs.media.bulletMarkShader || markShader==cgs.media.crackedMarkShader);
    qboolean ceiling = blood && dir[2] < -.65f;
    if(blood && (cg.intermissionStarted || (cg.snap && cg.snap->ps.pm_type==PM_INTERMISSION)))return;

    if ((!cg_addMarks.integer || !cg_impactMarkTime.integer) && !temporary) {
        return;
    }

    /* Expand substantial floor and wall stains before fitting to the surface.
     * Keep travelling droplets small and preserve the fragment budget. */
    if (blood && radius > 4.0f) radius += MIN(12.0f, (radius - 4.0f) * .44f);
    if (radius <= 0) {
        CG_Error("CG_ImpactMark called with <= 0 radius");
    }

    VectorNormalize2(dir, axis[0]);
    PerpendicularVector(axis[1], axis[0]);
    RotatePointAroundVector(axis[2], axis[0], axis[1], orientation);
    CrossProduct(axis[0], axis[2], axis[1]);

    texCoordScale = 0.5 * 1.0 / radius;

    for (i = 0; i < 3; i++) {
        originalPoints[0][i] = origin[i] - radius * axis[1][i] - radius * axis[2][i];
        originalPoints[1][i] = origin[i] + radius * axis[1][i] - radius * axis[2][i];
        originalPoints[2][i] = origin[i] + radius * axis[1][i] + radius * axis[2][i];
        originalPoints[3][i] = origin[i] - radius * axis[1][i] + radius * axis[2][i];
    }

    VectorScale(dir, -20, projection);
    numFragments = trap_CM_MarkFragments(4, (void*)originalPoints,
                                         projection, MAX_MARK_POINTS, markPoints[0],
                                         MAX_MARK_FRAGMENTS, markFragments);

    if (numFragments <= 0 || numFragments > MAX_MARK_FRAGMENTS) return;
    originalRadius = radius;
    VectorCopy(origin, maskCenter);
    if (!temporary) {
        numFragments = CG_MarkSupport(numFragments, markFragments, markPoints,
            origin, axis[0], 2.0f, blood && axis[0][2] > .65f,
            blood || (markShader && markShader == cgs.media.burnMarkShader),
            blood && fabs(axis[0][2]) < .65f, maskCenter, &radius);
        if (!numFragments) return;
        texCoordScale = .5f / radius;
    }

    colors[0] = red * 255;
    colors[1] = green * 255;
    colors[2] = blue * 255;
    colors[3] = alpha * 255;

    for (i = 0, mf = markFragments; i < numFragments; i++, mf++) {
        polyVert_t* v;
        polyVert_t verts[MAX_VERTS_ON_POLY];
        markPoly_t* mark;

        if (mf->numPoints < 3 || mf->numPoints > MAX_VERTS_ON_POLY ||
            mf->firstPoint < 0 || mf->firstPoint > MAX_MARK_POINTS - mf->numPoints) continue;
        for (j = 0, v = verts; j < mf->numPoints; j++, v++) {
            vec3_t delta;

            VectorCopy(markPoints[mf->firstPoint + j], v->xyz);

            VectorSubtract(v->xyz, maskCenter, delta);
            v->st[0] = 0.5 + DotProduct(delta, axis[1]) * texCoordScale;
            v->st[1] = 0.5 + DotProduct(delta, axis[2]) * texCoordScale;
            memcpy(v->modulate, colors, sizeof(colors));
        }

        if (radius < originalRadius) {
            mf->numPoints = CG_ClipStain(verts,mf->numPoints);
            if (mf->numPoints < 3) continue;
        }
        if (temporary) {
            trap_R_AddPolyToScene(markShader, mf->numPoints, verts);
            continue;
        }

        mark = blood?OQ_AllocStain():permanent?OQ_AllocImpact():CG_AllocMark();
        if (blood) OQ_BoundMark(&stainBounds[mark - bloodMarks], verts, mf->numPoints);
        else if (permanent) OQ_BoundMark(&impactBounds[mark - impacts], verts, mf->numPoints);
        mark->time = cg.time;
        mark->alphaFade = alphaFade;
        mark->markShader = markShader;
        mark->poly.numVerts = mf->numPoints;
        mark->color[0] = red;
        mark->color[1] = green;
        mark->color[2] = blue;
        mark->color[3] = alpha;
        memcpy(mark->verts, verts, mf->numPoints * sizeof(verts[0]));
        markTotal++;
        if (ceiling && mf->numPoints >= 3) {
            vec3_t a,b,area={0},cross;
            // One emitter on the largest admitted surface, even on split BSP faces.
            for (j=1;j<mf->numPoints-1;j++) {
                VectorSubtract(verts[j].xyz,verts[0].xyz,a);
                VectorSubtract(verts[j+1].xyz,verts[0].xyz,b);
                CrossProduct(a,b,cross);
                VectorAdd(area,cross,area);
            }
            float weight=fabsf(DotProduct(area,dir));
            if (weight>bestArea) {bestArea=weight;parent=mark;}
        }
    }
    if (parent) {
        OQ_CeilingStain(parent,dir);
    }
}

#define MARK_FADE_TIME 1000

void CG_AddMarks(void) {
    int j;
    markPoly_t *mp, *next;
    int t;
    int fade,life=cg_impactMarkTime.integer;
    oqMarkView_t view;
    if(cg.time<bloodClock || bloodWarmup!=(cg.warmup!=0))OQ_ClearRoundGore();
    bloodClock=cg.time;
    if (!cg_addMarks.integer || !cg_impactMarkTime.integer) {
        return;
    }

    if (bloodCount || impactCount) {
        int vertices=0;
        OQ_MarkView(&view);
        OQ_DrawStains(&view);
        for(int i=0;i<impactCount;i++){
            int slot=(impactHead+OQ_IMPACT_CAPACITY-1-i)%OQ_IMPACT_CAPACITY;
            markPoly_t *m=&impacts[slot];
            if(bloodWarmup && cg.time-m->time>=OQ_WARMUP_STAIN_MS){impactCount=i;break;}
            if(!OQ_MarkInView(&view,&impactBounds[slot]))continue;
            vertices+=m->poly.numVerts;
            if(vertices>8192)break;
            trap_R_AddPolyToScene(m->markShader,m->poly.numVerts,m->verts);
        }
    }
    mp = cg_activeMarkPolys.nextMark;
    for (; mp != &cg_activeMarkPolys; mp = next) {
        next = mp->nextMark;

        life=cg_impactMarkTime.integer;
        if (mp->markShader == cgs.media.plasmaContactShader) {
            life = MIN(life, 430);
            t = life - (cg.time - mp->time);
            if (t <= 0) {
                CG_FreeMarkPoly(mp);
                continue;
            }
            float k = Com_Clamp(0, 1, (float)t / life);
            for (j = 0; j < mp->poly.numVerts; ++j)
                for (int channel = 0; channel < 3; ++channel)
                    mp->verts[j].modulate[channel] = (byte)(255 * mp->color[channel] * k * k);
            trap_R_AddPolyToScene(mp->markShader, mp->poly.numVerts, mp->verts);
            continue;
        }
        if(mp->markShader==cgs.media.energyMarkShader && life>1500)life=1500;
        if (cg.time-mp->time > life) {
            CG_FreeMarkPoly(mp);
            continue;
        }

        if (mp->markShader == cgs.media.energyMarkShader) {
            fade = 450 - 450 * ((cg.time - mp->time) / 3000.0);
            if (fade < 255) {
                if (fade < 0) {
                    fade = 0;
                }
                if (mp->verts[0].modulate[0] != 0) {
                    for (j = 0; j < mp->poly.numVerts; j++) {
                        mp->verts[j].modulate[0] = mp->color[0] * fade;
                        mp->verts[j].modulate[1] = mp->color[1] * fade;
                        mp->verts[j].modulate[2] = mp->color[2] * fade;
                    }
                }
            }
        }

        t = life - (cg.time - mp->time);
        if (t < MARK_FADE_TIME) {
            fade = 255 * t / MARK_FADE_TIME;
            if (mp->alphaFade) {
                for (j = 0; j < mp->poly.numVerts; j++) {
                    mp->verts[j].modulate[3] = fade;
                }
            } else {
                for (j = 0; j < mp->poly.numVerts; j++) {
                    mp->verts[j].modulate[0] = mp->color[0] * fade;
                    mp->verts[j].modulate[1] = mp->color[1] * fade;
                    mp->verts[j].modulate[2] = mp->color[2] * fade;
                }
            }
        }

        trap_R_AddPolyToScene(mp->markShader, mp->poly.numVerts, mp->verts);
    }
}
