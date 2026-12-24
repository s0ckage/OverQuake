/* SPDX-License-Identifier: GPL-2.0-or-later
 * Sharpen luminance on opaque weapon paint once before upload. Keep the
 * source alpha, colour balance, authored creases and material maps intact. */
static void R_WeaponDetail(const char *name, byte *rgba, int w, int h) {
    byte *luma;
    int i, x, y, tube;
    if (!rgba || w<3 || h<3 || w>4096 || h>4096) return;
    if (!Q_stricmpn(name,"ova/ql/",7)) name+=7;
    if (Q_stricmpn(name,"models/weapons2/",16) && Q_stricmpn(name,"models/weapons/",15)
        && Q_stricmpn(name,"models/ova/weapons/",19) && Q_stricmpn(name,"models/ova/hq/",14)
        && Q_stricmpn(name,"oqhq/",5)) return;
    if (Q_stristr(name,"flash") || Q_stristr(name,"flare") || Q_stristr(name,"glow")
        || Q_stristr(name,"bright") || Q_stristr(name,"@blur")) return;
    /* The stock steel occupies only the upper strip. Do not brighten
       the housing, emissive masks, custom resolutions or the world. */
    tube=w==256 && h==256 && (!Q_stricmp(name,"models/weapons2/rocketl/rocketl") ||
        !Q_stricmp(name,"models/weapons2/rocketl/rocketl.tga") ||
        !Q_stricmp(name,"models/weapons2/rocketl/rocketl.jpg"));
    luma=ri.Malloc(w*h);
    for (i=0;i<w*h;++i) {
        const byte *c=rgba+4*i;
        luma[i]=(54*c[0]+183*c[1]+19*c[2])>>8;
    }
    for (y=1;y<h-1;++y) for(x=1;x<w-1;++x) {
        int k=y*w+x, delta, channel;
        byte *p=rgba+4*k;
        if (p[3]<250 || p[-1]<250 || p[7]<250 || p[3-4*w]<250 || p[3+4*w]<250) continue;
        delta=(4*luma[k]-luma[k-w]-luma[k+w]-luma[k-1]-luma[k+1])/7;
        if (tube && x>=49 && y<77 && luma[k]>16 && luma[k]<230) {
            int lift=(luma[k]-16)*(230-luma[k])/560;
            int detail=delta*2;
            delta=lift+(detail>13?13:detail< -13?-13:detail);
        } else if (delta>12 || delta< -12) continue;
        for (channel=0;channel<3;channel++) {
            int n=p[channel]+delta;
            p[channel]=(byte)(n<0?0:n>255?255:n);
        }
    }
    ri.Free(luma);
}
