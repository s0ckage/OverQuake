/* SPDX-License-Identifier: MIT
 * Pixel reticle shared by the menu and client. Anchor odd strokes on the same
 * central pixel. Draw the union of arms once, then replicate whole pixels. */
static void Aim_Rect(float x,float y,float w,float h) {
    if(w<=0 || h<=0)return;
    trap_R_DrawStretchPic(x,y,w,h,0,0,0,0,AIM_WHITE);
}
static void Aim_Draw(float *v,int weapon,float x,float y,float zoom,vec4_t ink){
    vec4_t pen;
    float k,cx,cy,half,gap,length,pad,radius,inner,outer,dot;
    int pass,i,top;
    const aimStencil *stamp;
    if(!v[A_Draw])return;
    stamp=v[A_Pattern]?Aim_Stencil(weapon):NULL;
    k=v[A_Scale]*zoom;
    x=floor(x);y=floor(y);
    half=.5f*v[A_Thickness];
    cx=x-floor(half*k);
    cy=y-floor(half*k);
    gap=v[A_Gap]*k;
    length=v[A_Length]*k;
    top=!v[A_T];
    for(pass=1;pass>=0;--pass){
        pad=0;
        if(pass){
            if(!v[A_Outline] || !v[A_OutlineAlpha])continue;
            pad=k*v[A_OutlineThickness];
            pen[0]=v[A_EdgeRed];pen[1]=v[A_EdgeGreen];pen[2]=v[A_EdgeBlue];
            pen[3]=v[A_OutlineAlpha];
        }else{
            pen[0]=ink[0];pen[1]=ink[1];pen[2]=ink[2];pen[3]=v[A_InnerAlpha];
        }
        trap_R_SetColor(pen);
        if(stamp){
            for(i=0;i<stamp->count;i++){
                const aimRun *r=&stamp->spans[i];
                if(r->frame==pass)Aim_Rect(x+r->x*k,y+r->y*k,r->w*k,k);
            }
            continue;
        }
        if(length>0 && pen[3]>0){
            /* Draw the horizontal union once. Only submit vertical spans
             * outside that union. Short, wide arms have exposed side strips. */
            float bar=2*half*k+2*pad;
            float mx=cx+half*k,my=cy+half*k;
            float offset=((int)v[A_Thickness]&1)?.5f*k:0;
            inner=gap+(gap>0?offset:-offset)-pad;
            outer=gap+offset+length+pad;
            radius=half*k+pad;
            if(inner>0){
                Aim_Rect(mx-outer,cy-pad,outer-inner,bar);
                Aim_Rect(mx+inner,cy-pad,outer-inner,bar);
            }else{
                Aim_Rect(mx-outer,cy-pad,2*outer,bar);
            }
            if(inner>=radius){
                if(top)Aim_Rect(cx-pad,my-outer,bar,outer-inner);
                Aim_Rect(cx-pad,my+inner,bar,outer-inner);
            }else{
                float extent=outer<radius?outer:radius;
                if(outer>radius){
                    if(top)Aim_Rect(cx-pad,my-outer,bar,outer-radius);
                    Aim_Rect(cx-pad,my+radius,bar,outer-radius);
                }
                if(inner>0){
                    if(top)Aim_Rect(mx-inner,my-extent,2*inner,extent-inner);
                    Aim_Rect(mx-inner,my+inner,2*inner,extent-inner);
                }
                if(outer<radius){
                    float side=radius-outer;
                    if(top && inner<=0){
                        Aim_Rect(cx-pad,my-outer,side,2*outer);
                        Aim_Rect(mx+outer,my-outer,side,2*outer);
                    }else{
                        if(top){
                            Aim_Rect(cx-pad,my-outer,side,outer-inner);
                            Aim_Rect(mx+outer,my-outer,side,outer-inner);
                        }
                        Aim_Rect(cx-pad,my+inner,side,outer-inner);
                        Aim_Rect(mx+outer,my+inner,side,outer-inner);
                    }
                }
            }
        }
        if(v[A_Dot]){
            float pos=floor(v[A_DotSize]*k*.5f);
            dot=v[A_DotSize]*k+2*pad;
            if(!pass){pen[3]=v[A_DotAlpha];trap_R_SetColor(pen);}
            Aim_Rect(x-pos-pad,y-pos-pad,dot,dot);
        }
    }
    trap_R_SetColor(NULL);
}
