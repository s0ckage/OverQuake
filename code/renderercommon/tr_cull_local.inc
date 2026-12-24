/* SPDX-License-Identifier: GPL-2.0-or-later
 * Project the local box onto each plane, using its support interval.
 * At a rounding boundary use the original corner test. */
static int CullBoundary(const vec3_t bounds[2],const cplane_t *p) {
    int k,mask=0;
    for(k=0;k<8;++k) {
        vec3_t v;
        VectorMA(tr.or.origin,bounds[k&1][0],tr.or.axis[0],v);
        VectorMA(v,bounds[(k>>1)&1][1],tr.or.axis[1],v);
        VectorMA(v,bounds[k>>2][2],tr.or.axis[2],v);
        mask |= DotProduct(v,p->normal)>p->dist ? 1:2;
        if(mask==3)break;
    }
    return mask;
}
int R_CullLocalBox(const vec3_t bounds[2]) {
    int i,result=CULL_IN;
    vec3_t center,half;
    if(r_nocull->integer)return CULL_CLIP;
    for(i=0;i<3;++i){
        center[i]=.5f*(bounds[1][i]+bounds[0][i]);
        half[i]=.5f*(bounds[1][i]-bounds[0][i]);
    }
    for(i=0;i<4;++i){
        const cplane_t *p=&tr.viewParms.frustum[i];
        vec3_t n;
        float d,r;
        n[0]=DotProduct(tr.or.axis[0],p->normal);
        n[1]=DotProduct(tr.or.axis[1],p->normal);
        n[2]=DotProduct(tr.or.axis[2],p->normal);
        d=DotProduct(tr.or.origin,p->normal)-p->dist+DotProduct(n,center);
        r=fabsf(n[0]*half[0])+fabsf(n[1]*half[1])+fabsf(n[2]*half[2]);
        if(d < -r-.0625f)return CULL_OUT;
        if(d > r+.0625f)continue;
        if(fabsf(fabsf(d)-r)<=.0625f){
            const int mask=CullBoundary(bounds,p);
            if(mask==2)return CULL_OUT;
            if(mask==1)continue;
        }
        result=CULL_CLIP;
    }
    return result;
}
