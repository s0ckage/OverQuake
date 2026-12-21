// SPDX-License-Identifier: GPL-2.0-or-later
/* MarkFragments clips a prism, not a collision surface. Select the sheet
 * touched by the hit before allocating persistent marks or starting drips. */
#ifndef CG_MARK_SUPPORT_H
#define CG_MARK_SUPPORT_H

typedef struct {
    vec3_t lo, hi;
    int linked;
} markBounds_t;

/* Two brush faces may be split at different places. Require actual edge
 * contact, including T junctions. Nearby, parallel steps do not qualify. */
static qboolean CG_MarkJoined(const markFragment_t *a, const markFragment_t *b, vec3_t *points) {
    int i, j;
    vec3_t edge, delta, off;
    vec3_t *p = points + a->firstPoint, *q = points + b->firstPoint;
    for (i = 0; i < a->numPoints; i++) {
        float len2;
        VectorSubtract(p[(i+1)%a->numPoints], p[i], edge);
        len2 = DotProduct(edge, edge);
        if (len2 < .0001f) continue;
        for (j = 0; j < b->numPoints; j++) {
            float lo,hi,t;
            VectorSubtract(q[j],p[i],delta);
            lo = DotProduct(delta,edge) / len2;
            VectorMA(delta,-lo,edge,off);
            if (DotProduct(off,off) > .00390625f) continue;
            VectorSubtract(q[(j+1)%b->numPoints],p[i],delta);
            hi = DotProduct(delta,edge) / len2;
            VectorMA(delta,-hi,edge,off);
            if (DotProduct(off,off) > .00390625f) continue;
            if (hi < lo) { t=hi; hi=lo; lo=t; }
            if (lo < 0) lo=0;
            if (hi > 1) hi=1;
            if (hi>lo && (hi-lo)*(hi-lo)*len2>.0001f) return qtrue;
        }
    }
    return qfalse;
}

/* Find the nearest exposed edge of the projected footprint. A BSP seam
 * always has points on both sides. Fit the same clamped mask to all faces,
 * preserving its round aspect and leaving impact geometry untouched. */
static void CG_FitStain(int count, markFragment_t *frags, vec3_t *points,
                        const vec3_t normal, vec3_t center, float *radius) {
    int pass, i, j, k, m;
    for (pass = 0; pass < 3; pass++) {
        vec3_t best;
        float limit = *radius - .125f;
        qboolean found = qfalse;
        for (i = 0; i < count; i++) {
            int n = frags[i].numPoints;
            vec3_t *p = points + frags[i].firstPoint;
            for (j = 0; j < n; j++) {
                vec3_t edge, side, d;
                float dist, plane;
                VectorSubtract(p[(j+1)%n], p[j], edge);
                CrossProduct(edge, normal, side);
                if (VectorNormalize(side) < .125f) continue;
                VectorSubtract(p[(j+2)%n], p[j], d);
                if (DotProduct(d,side) < 0) VectorScale(side,-1,side);
                plane = DotProduct(p[j],side);
                dist = DotProduct(center,side) - plane;
                if (dist >= limit || dist < -.5f) continue;
                for (k = 0; k < count; k++) {
                    if (k == i) continue;
                    for (m = 0; m < frags[k].numPoints; m++) {
                        if (DotProduct(points[frags[k].firstPoint+m],side) < plane-.125f) break;
                    }
                    if (m < frags[k].numPoints) break;
                }
                if (k != count) continue;
                VectorCopy(side,best);
                limit = dist;
                found = qtrue;
            }
        }
        if (!found) break;
        {
            float inset = (*radius - limit) * .5f;
            if (inset > *radius*.55f) inset = *radius*.55f;
            VectorMA(center,inset,best,center);
            *radius -= inset;
        }
    }
}

/* Collision patches are thin sheets. Their coarse chords may be up to
 * SUBDIVIDE_DISTANCE from the rendered grid. Only relax depth after the
 * normal test failed, and only at a confirmed, non-solid-backed contact.
 * A regular brush, another wall, a gap or a material veto must still win. */
static qboolean CG_StainPatchContact(const vec3_t origin, const vec3_t normal, float distance) {
    trace_t hit;
    vec3_t start, end, beyond;
    VectorMA(origin, 1.0f, normal, start);
    VectorMA(origin, -1.0f, normal, end);
    trap_CM_BoxTrace(&hit,start,end,NULL,NULL,0,CONTENTS_SOLID);
    if (hit.startsolid || hit.allsolid || hit.fraction >= 1.0f ||
        DotProduct(hit.plane.normal,normal) < .96f ||
        (hit.surfaceFlags & (SURF_SKY|SURF_NOIMPACT|SURF_NOMARKS|SURF_NODRAW))) return qfalse;
    VectorMA(hit.endpos, -.375f, normal, beyond);
    if (trap_CM_PointContents(beyond,0) & CONTENTS_SOLID) return qfalse;
    VectorMA(origin, distance, normal, end);
    if (distance > 0) VectorMA(hit.endpos, .375f, normal, beyond);
    trap_CM_BoxTrace(&hit,beyond,end,NULL,NULL,0,CONTENTS_SOLID);
    return !hit.startsolid && !hit.allsolid && hit.fraction == 1.0f;
}

static int CG_MarkSupport(int count, markFragment_t *frags, vec3_t *points,
                          const vec3_t origin, const vec3_t normal, float reach,
                          qboolean planar, qboolean fit, qboolean wallBlood, vec3_t center, float *radius) {
    markBounds_t bounds[MAX_MARK_FRAGMENTS];
    int queue[MAX_MARK_FRAGMENTS];
    int i,j,k,n=0,head=0,tail=0,seed=-1;
    float nearest=0, patchDepth=0;
    int patchSeed=-1;
    if (count<=0 || count>MAX_MARK_FRAGMENTS) return 0;
    for (i=0; i<count; i++) {
        markFragment_t f=frags[i];
        vec3_t *p, a, b, cross, area;
        float distance, length, facing, low=0, high=0;
        if (f.numPoints<3 || f.numPoints>MAX_VERTS_ON_POLY ||
            f.firstPoint<0 || f.firstPoint>MAX_MARK_POINTS-f.numPoints) continue;
        p=points+f.firstPoint;
        VectorClear(area);
        for(j=1;j<f.numPoints-1;j++) {
            VectorSubtract(p[j],p[0],a);
            VectorSubtract(p[j+1],p[0],b);
            CrossProduct(a,b,cross);
            VectorAdd(area,cross,area);
        }
        length=VectorNormalize(area);
        if (Q_isnan(length) || length<.0001f) continue;
        facing=DotProduct(area,normal);
        if (fabs(facing)<.65f) continue;
        VectorCopy(p[0],bounds[n].lo);
        VectorCopy(p[0],bounds[n].hi);
        bounds[n].linked=0;
        for(j=0; j<f.numPoints; j++) {
            float depth;
            VectorSubtract(p[j],origin,a);
            depth=DotProduct(a,normal);
            if (Q_isnan(depth)) break;
            if (!j || depth<low) low=depth;
            if (!j || depth>high) high=depth;
            for(k=0;k<3;k++) {
                if(p[j][k]<bounds[n].lo[k]) bounds[n].lo[k]=p[j][k];
                if(p[j][k]>bounds[n].hi[k]) bounds[n].hi[k]=p[j][k];
            }
        }
        if(j!=f.numPoints || (planar && high-low>.25f)) continue;
        /* Intersect the hit ray with the face. Prefer a face covering the
         * contact, never a larger fragment on the far side of the brush. */
        VectorSubtract(p[0],origin,a);
        distance=DotProduct(a,area)/facing;
        if((distance>=-reach && distance<=.75f) ||
           (wallBlood && fabs(facing)>=.90f && fabs(distance)<=16.25f)) {
            vec3_t hit;
            float gap=0;
            VectorMA(origin,distance,normal,hit);
            for(j=0;j<f.numPoints;j++) {
                float d;
                VectorSubtract(p[(j+1)%f.numPoints],p[j],a);
                CrossProduct(a,area,cross);
                if(VectorNormalize(cross)<.0001f) continue;
                VectorSubtract(hit,p[j],b);
                d=DotProduct(b,cross);
                if(d>gap)gap=d;
            }
            if(distance < -reach || distance > .75f) {
                if(gap<=.125f && (patchSeed<0 || fabs(distance)<fabs(patchDepth))) {
                    patchSeed=n;
                    patchDepth=distance;
                }
            } else if(gap<=.75f && (seed<0 || fabs(distance)+gap<nearest)) {
                seed=n;
                nearest=fabs(distance)+gap;
            }
        }
        frags[n++]=f;
    }
    if(seed<0 && patchSeed>=0 && CG_StainPatchContact(origin,normal,patchDepth))
        seed=patchSeed;
    if(seed<0)return 0;
    queue[tail++]=seed;
    bounds[seed].linked=1;
    while(head<tail && tail<n) {
        i=queue[head++];
        for(j=0;j<n;j++) {
            if(bounds[j].linked)continue;
            for(k=0;k<3;k++)
                if(bounds[i].hi[k]+.125f<bounds[j].lo[k] ||
                   bounds[j].hi[k]+.125f<bounds[i].lo[k])break;
            if(k!=3)continue;
            if(!CG_MarkJoined(frags+i,frags+j,points))continue;
            bounds[j].linked=1;
            queue[tail++]=j;
        }
    }
    for(i=0,j=0;i<n;i++)if(bounds[i].linked)frags[j++]=frags[i];
    if(fit)CG_FitStain(j,frags,points,normal,center,radius);
    return j;
}
/* Reclip a fitted mask in UV space. This also keeps the emitter positions
 * and per-fragment visibility tests on the part that is actually drawn. */
static int CG_ClipStain(polyVert_t *verts, int count) {
    polyVert_t scratch[2][MAX_VERTS_ON_POLY+4];
    int side,j,k;
    memcpy(scratch[0],verts,count*sizeof(*verts));
    for(side=0;side<4;side++) {
        int axis=side>>1, out=0;
        polyVert_t *src=scratch[side&1], *dst=scratch[1-(side&1)];
        for(j=0;j<count;j++) {
            polyVert_t *a=src+j, *b=src+(j+1)%count;
            float x=a->st[axis], y=b->st[axis];
            if(side&1){ x=1-x; y=1-y; }
            if(x>=0) {
                if(out>=MAX_VERTS_ON_POLY+4)return 0;
                dst[out++]=*a;
            }
            if((x<0 && y>0) || (x>0 && y<0)) {
                float t=x/(x-y);
                if(out>=MAX_VERTS_ON_POLY+4)return 0;
                dst[out]=*a;
                for(k=0;k<3;k++)dst[out].xyz[k]+=t*(b->xyz[k]-a->xyz[k]);
                dst[out].st[axis]=(float)(side&1);
                dst[out].st[1-axis]+=t*(b->st[1-axis]-a->st[1-axis]);
                out++;
            }
        }
        if(out<3)return 0;
        count=out;
    }
    if(count>MAX_VERTS_ON_POLY)return 0;
    memcpy(verts,scratch[0],count*sizeof(*verts));
    return count;
}
#endif
