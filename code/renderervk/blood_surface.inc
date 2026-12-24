// SPDX-License-Identifier: GPL-2.0-or-later
// Reuse the game-provided trajectory, orientation and fade. No simulation,
// traces, texture lookups or random number state in the submission path.
static int RB_BloodDetail(const vec3_t pos, float size) {
    static int frame, used;
    float d=DistanceSquared(pos,backEnd.viewParms.or.origin);
    if (frame!=backEnd.viewParms.frameCount) { frame=backEnd.viewParms.frameCount; used=0; }
    if (used>=128 || d>1024.f*1024.f || d>size*size*144400.f) return 0;
    used++;
    return 1;
}

// Rounded, tapered droplet with a raised centre. A single fan, smoothly
// interpolated coverage and a small wet highlight on the upper shoulder.
static void RB_BloodDrop(const vec3_t pos,const vec3_t side,const vec3_t axis,color4ub_t color) {
    static const float ring[7][3]={{0,.13f,1},{0,1,0},{.71f,.5f,0},{.61f,-.42f,0},
        {0,-1,0},{-.61f,-.42f,0},{-.71f,.5f,0}};
    int i,base;
    float size=VectorLength(side);
    if (!RB_BloodDetail(pos,size)) { RB_AddQuadStamp(pos,side,axis,color);return; }
#ifdef USE_VBO
    VBO_Flush();
#endif
    RB_CHECKOVERFLOW(7,18);
#ifdef USE_VBO
    tess.surfType=SF_TRIANGLES;
#endif
    base=tess.numVertexes;
    for (i=0;i<7;i++) {
        int v=tess.numVertexes++;
        color4ub_t tint=color;
        float x=ring[i][0], y=ring[i][1];
        VectorMA(pos,x,side,tess.xyz[v]);
        VectorMA(tess.xyz[v],y,axis,tess.xyz[v]);
        VectorMA(tess.xyz[v],-.45f*size*ring[i][2],backEnd.viewParms.or.axis[0],tess.xyz[v]);
        VectorScale(backEnd.viewParms.or.axis[0],-1,tess.normal[v]);
        tess.texCoords[0][v][0]=.5f+.44f*x;
        tess.texCoords[0][v][1]=.5f-.4f*y;
        if (i) {
            tint.rgba[3]=(byte)(color.rgba[3]*(.25f+.14f*y));
            tint.rgba[0]=(byte)(color.rgba[0]*(.85f+.13f*y));
            tess.indexes[tess.numIndexes++]=base;
            tess.indexes[tess.numIndexes++]=v;
            tess.indexes[tess.numIndexes++]=base+(i==6?1:i+1);
        } else {
            tint.rgba[1]=(byte)MIN(255,tint.rgba[1]+10);
            tint.rgba[2]=(byte)MIN(255,tint.rgba[2]+8);
        }
        tess.vertexColors[v]=tint;
    }
}

static void RB_BloodMist(const vec3_t pos,const vec3_t side,const vec3_t axis,color4ub_t color) {
    float r=VectorLength(side);
    vec3_t offset,x,y;
    if (!RB_BloodDetail(pos,r)) {RB_AddQuadStamp(pos,side,axis,color);return;}
    // Far-to-near slices share the sprite batch and depth-test independently.
    // Offset along the already randomized sprite axes. No camera feedback.
    VectorMA(pos,.18f*r,backEnd.viewParms.or.axis[0],offset);
    VectorMA(offset,-.14f,side,offset);
    VectorScale(side,.91f,x);VectorScale(axis,.81f,y);
    color.rgba[3]=(byte)(color.rgba[3]*.58f);
    RB_AddQuadStamp(offset,x,y,color);
    VectorMA(pos,-.16f*r,backEnd.viewParms.or.axis[0],offset);
    VectorMA(offset,.19f,side,offset);
    VectorScale(axis,.72f,x);VectorScale(side,-.85f,y);
    RB_AddQuadStamp(offset,x,y,color);
}
