// SPDX-License-Identifier: GPL-2.0-or-later
// Registration only. Never use an image supplied by a cache as the authority
// for path selection, dimensions, transparency or material eligibility.
enum { LM_SKIP, LM_UNKNOWN, LM_STONE, LM_CONCRETE, LM_WOOD, LM_POLYMER, LM_METAL,
       LM_FLESH, LM_RUBBER, LM_CLOTH, LM_SKIN_TONE };
enum { LM_WORLD, LM_GUN, LM_SKIN, LM_ITEM, LM_GIB };
typedef struct { byte rough, metal; float slope; } lmFinish_t;
static const lmFinish_t lmFinish[] = {
    {255,0,0}, {205,0,.25f}, {202,0,1.f}, {218,0,.84f},
    {184,0,.62f}, {169,0,.30f}, {137,148,.53f}, {164,0,.28f},
    {215,0,.16f}, {226,0,.15f}, {182,0,.08f}
};
static int LM_Class(const char *s) {
    if (Q_stristr(s,"rubber") || Q_stristr(s,"tire") || Q_stristr(s,"grip")) return LM_RUBBER;
    if (Q_stristr(s,"cloth") || Q_stristr(s,"fabric") || Q_stristr(s,"leather") ||
        Q_stristr(s,"pants") || Q_stristr(s,"sleeve")) return LM_CLOTH;
    if (Q_stristr(s,"flesh") || Q_stristr(s,"organic") || Q_stristr(s,"meat")) return LM_FLESH;
    if (Q_stristr(s,"skin") || Q_stristr(s,"face")) return LM_SKIN_TONE;
    if (Q_stristr(s,"plastic") || Q_stristr(s,"polymer")) return LM_POLYMER;
    if (Q_stristr(s,"metal") || Q_stristr(s,"steel") || Q_stristr(s,"plate") ||
        Q_stristr(s,"chrome") || Q_stristr(s,"grate") || Q_stristr(s,"iron")) return LM_METAL;
    if (Q_stristr(s,"wood") || Q_stristr(s,"plank") || Q_stristr(s,"timber")) return LM_WOOD;
    if (Q_stristr(s,"concrete") || Q_stristr(s,"cement") || Q_stristr(s,"plaster")) return LM_CONCRETE;
    if (Q_stristr(s,"rock") || Q_stristr(s,"stone") || Q_stristr(s,"brick") || Q_stristr(s,"marble")) return LM_STONE;
    return LM_UNKNOWN;
}

static int LM_Protected(const char *s) {
    static const char *const names[] = {"bright","skinflat","fullbright","/red","/blue","_red","_blue",
        "team","flag","banner","logo","portal","tele","lava","slime","water","sky","flame","glass",
        "glow","light","flare","decal","effect","energy","plasma_glo","splash","fog","beam",
        "emiss","neon","translucent","_spec","_norm","_bump","_mask","_alpha","_gloss","_emit","_env","_height"};
    unsigned i;
    for (i=0;i<sizeof(names)/sizeof(names[0]);i++) if (Q_stristr(s,names[i])) return 1;
    return 0;
}

int R_LegacyShaderHint(const char *name,const char *text) {
    char body[2048];
    int depth=0,n=0,kind;
    if (!r_legacyMaterials || !r_legacyMaterials->integer || !tr.legacyRegistration ||
        r_picmip->integer || r_mapGreyScale->value>0 || (LM_Protected(name) && !Q_stristr(name,"ova_gore/"))) return LM_SKIP;
#ifdef LEGACY_OQ
    if (!r_oqMaterials->integer || !r_oqNormalMapping->integer || !r_oqSpecularMapping->integer)
        return LM_SKIP;
#else
    if (!r_pbr->integer || !r_normalMapping->integer || !r_specularMapping->integer ||
        !Q_stricmpn(name,"ova/ql/",7)) return LM_SKIP;
#endif
    kind=LM_Class(name);
    if (!text) return kind;
    // Examine just this definition without disturbing the engine parser.
    while (*text && n<(int)sizeof(body)-1) {
        char c=*text++;
        body[n++]=c;
        if (c=='{') depth++;
        if (c=='}' && --depth==0) break;
    }
    if (!n || body[n-1]!='}' || depth) return LM_SKIP;
    body[n]=0;
    // A static detail stage may scale its own UVs. It never owns the base colour.
    {
        const char *detail=Q_stristr(body,"tcMod scale ");
        if (detail && Q_stristr(detail,"detail") && !Q_stristr(detail,"tcMod scroll") &&
            !Q_stristr(detail,"tcMod rotate")) memset(body+(detail-body),32,5);
    }
    if (Q_stristr(body,"animMap") || Q_stristr(body,"videoMap") || Q_stristr(body,"tcMod") ||
        Q_stristr(body,"tcGen environment") || Q_stristr(body,"alphaFunc") || Q_stristr(body,"alphaGen") ||
        Q_stristr(body,"deformVertexes") || Q_stristr(body,"surfaceparm trans") ||
        Q_stristr(body,"surfaceLight") || Q_stristr(body,"glow") || Q_stristr(body,"rgbGen wave") ||
        Q_stristr(body,"rgbGen entity") || Q_stristr(body,"normalMap") || Q_stristr(body,"bumpMap") ||
        Q_stristr(body,"pbrMap") || Q_stristr(body,"specularMap") || Q_stristr(body,"additive"))
        return LM_SKIP;
    if (Q_stristr(body,"blendFunc") && (!Q_stristr(body,"$lightmap") || Q_stristr(body,"GL_ONE") ||
        Q_stristr(body,"blendFunc add") || Q_stristr(body,"alpha") || Q_stristr(body,"blendFunc blend")))
        return LM_SKIP;
    return kind==LM_UNKNOWN ? LM_Class(body) : kind;
}

static int LM_Group(const char *s) {
    if (!Q_stricmpn(s,"textures/ova_gore/gibs/",23) || !Q_stricmpn(s,"models/ova_gore/",16)) return LM_GIB;
    if (LM_Protected(s)) return -1;
    if (!Q_stricmpn(s,"textures/",9)) return LM_WORLD;
    if (!Q_stricmpn(s,"models/weapons",14)) return LM_GUN;
    if (!Q_stricmpn(s,"models/players/",15)) return LM_SKIN;
    if (!Q_stricmpn(s,"models/powerups/",16) || !Q_stricmpn(s,"models/items/",13) ||
        !Q_stricmpn(s,"models/ammo/",12)) return LM_ITEM;
    return -1;
}

static unsigned LM_Hash(const byte *data,int bytes,unsigned key) {
    int i;
    for (i=0;i<bytes;i++) key=(key^data[i])*16777619u;
    return key;
}

static float lmLinear[256];
static byte lmEncode[4097];
static void LM_Transfer(void) {
    int i;
    if (lmEncode[4096]) return;
    for (i=0;i<256;i++) {
        float v=i/255.f;
        lmLinear[i]=v<=.04045f?v/12.92f:powf((v+.055f)/1.055f,2.4f);
    }
    for (i=0;i<=4096;i++) {
        float v=i/4096.f;
        lmEncode[i]=(byte)(.5f+255.f*(v<=.0031308f?12.92f*v:1.055f*powf(v,1.f/2.4f)-.055f));
    }
}

static void LM_Bake(byte *data,const byte *src,int w,int h,int group,int kind) {
    int count=w*h,i,grain=0,warm=0,neutral=0;
    byte *normal=data+4*count,*orm=normal+4*count;
    // The output colour plane serves as luminance scratch until relief is baked.
    byte *y=data;
    float mean=0;
    LM_Transfer();
    for (i=0;i<count;i++) {
        const byte *s=src+4*i;
        float l=.2126f*lmLinear[s[0]]+.7152f*lmLinear[s[1]]+.0722f*lmLinear[s[2]];
        mean+=l;
        y[i]=lmEncode[(int)(4096.f*l+.5f)];
        if (i%w) grain+=abs(y[i]-y[i-1]);
        warm+=s[0]>s[1]+12 && s[1]>s[2]+8;
        neutral+=abs(s[0]-s[1])+abs(s[1]-s[2])<24;
    }
    mean/=count;
    if (group==LM_GIB) kind=LM_FLESH;
    if (kind==LM_UNKNOWN) {
        if (group==LM_WORLD && warm>count/2 && grain<count*14) kind=LM_WOOD;
        else if (group==LM_WORLD && neutral>count/2 && grain>count*11) kind=LM_CONCRETE;
        else if (group==LM_GUN || group==LM_ITEM) kind=LM_POLYMER;
        else if (group==LM_SKIN) kind=LM_CLOTH;
    }
    R_BakeRelief(normal,y,w,h,group!=LM_WORLD,kind==LM_METAL);
    for (i=0;i<count;i++) {
        const byte *s=src+4*i;
        byte *n=normal+4*i,*p=orm+4*i,*d=data+4*i;
        int peak=MAX(s[0],MAX(s[1],s[2])),low=MIN(s[0],MIN(s[1],s[2]));
        int region=kind,edge=0,c;
        const lmFinish_t *f;
        float colour=Com_Clamp(0.f,1.f,(peak-low-32)*.011f);
        float nx,ny,inv,rough,metal,confidence;
        /* RGB boundaries give evidence of paint or an atlas seam, not
         * geometric depth. Reject local chroma jumps even on dark pigments. */
        if(i%w<2 || i%w>=w-2 || i<2*w || i>=count-2*w)edge=group==LM_WORLD?0:255;
        else {
            int j;
            for(j=0;j<4;j++) {
                const byte *t=s+4*(j==0?-1:j==1?1:j==2?-w:w);
                int green=t[1]-s[1];
                int change=MAX(abs(t[0]-s[0]-green),abs(t[2]-s[2]-green));
                if(group!=LM_WORLD)change=MAX(change,abs(green)-18);
                edge=MAX(edge,change);
            }
        }
        if(group!=LM_WORLD && group!=LM_GIB) {
            if(group==LM_SKIN && s[0]>s[1]+14 && s[1]>s[2]+5 && peak>63)region=LM_SKIN_TONE;
            else if(region==LM_METAL && peak-low>74)region=LM_POLYMER;
            else if(region==LM_POLYMER && peak<50)region=LM_RUBBER;
        }
        f=&lmFinish[region];
        confidence=Com_Clamp(0.f,1.f,(48-edge)/36.f)*Com_Clamp(0.f,1.f,(246-peak)/27.f);
        if(group!=LM_WORLD)confidence*=1.f-colour;
        nx=(n[0]-128)*f->slope*confidence/127.f;
        ny=(n[1]-128)*f->slope*confidence/127.f;
        inv=127.f/sqrtf(1.f+nx*nx+ny*ny);
        n[0]=(byte)(128.5f+nx*inv);n[1]=(byte)(128.5f+ny*inv);n[2]=(byte)(128.5f+inv);
        rough=MIN(234.f,f->rough+colour*9.f+MIN(14.f,(fabsf(nx)+fabsf(ny))*79.f));
        metal=f->metal*(1.f-colour)*Com_Clamp(0.f,1.f,(peak-34)/67.f)*confidence;
#ifdef LEGACY_OQ
        p[0]=255-(byte)((255-p[0])*confidence);
        p[1]=(byte)rough;p[2]=(byte)metal;
        if (group!=LM_WORLD) n[3]=region==LM_CLOTH?148:region==LM_RUBBER?151:158;
#else
        p[2]=(byte)(p[2]*confidence);
        p[0]=(byte)(255.f-rough);p[1]=(byte)metal;
        if(group==LM_WORLD && (kind==LM_STONE || kind==LM_CONCRETE))
            n[3]=255-MIN(32,p[2]*(kind==LM_STONE?4:3));
#endif
        // Keep full-bright accents and hue-coded equipment readable.
        if (peak>=246 || group!=LM_WORLD) {memcpy(d,s,4);continue;}
        {
            float l=.2126f*lmLinear[s[0]]+.7152f*lmLinear[s[1]]+.0722f*lmLinear[s[2]];
            float highlight=Com_Clamp(0,1,(l-mean-.10f)*2.1f);
            float shadow=Com_Clamp(0,1,(mean-l)*4.f);
            float gain=1.f-.095f*highlight+.035f*shadow;
            float desat=colour*(kind==LM_WOOD?.05f:.12f);
            float strength=MIN(1.f,(246-peak)*.05f);
            for (c=0;c<3;c++) {
                float v=lmLinear[s[c]], target=(v+(l-v)*desat)*gain;
                d[c]=lmEncode[(int)(.5f+4096.f*Com_Clamp(0.f,1.f,v+(target-v)*strength))];
            }
            d[3]=255;
        }
    }
}

static void LM_Free(void *raw,int hit) {
#ifdef LEGACY_OQ
    if (hit) {ri.FS_FreeFile(raw);return;}
#else
    (void)hit;
#endif
    ri.Free(raw);
}

static image_t *R_LegacyUpload(const char *name,const char *path,byte *pic,int w,int h,imgFlags_t flags) {
    int i,group,kind=tr.legacyHint,count,bytes,hit=0;
    char file[MAX_QPATH],id[MAX_QPATH];
    unsigned key,check;
    void *raw=NULL;
    byte *data;
    image_t *src,*n,*p;
    imgFlags_t mf=IMGFLAG_NOLIGHTSCALE|IMGFLAG_NO_COMPRESSION|IMGFLAG_MIPMAP;
    if (!kind || !tr.legacyRegistration || !path || w<16 || h<16 || w>1024 || h>1024 ||
        !(flags & IMGFLAG_MIPMAP) || (flags & (IMGFLAG_LIGHTMAP|IMGFLAG_NOLIGHTSCALE)) ||
        tr.numImages+4>=MAX_DRAWIMAGES || tr.legacyCount>=384) return NULL;
    group=LM_Group(name);
    if (group<0 || LM_Group(path)!=group || (group==LM_WORLD && !tr.mapLoading)) return NULL;
    count=w*h; bytes=count*12;
    if (tr.legacyBytes+11*count>(group==LM_WORLD?32:40)*1024*1024) return NULL;
#ifdef LEGACY_OQ
    if ((!tr.localMaterials && group!=LM_GIB) || tr.oqReliefBytes+11*count>48*1024*1024) return NULL;
    if ((flags&IMGFLAG_UI) || (group==LM_WORLD && (!VK_UseMaterialMaps() || r_oqNatural->value<=0))) return NULL;
    if (group==LM_WORLD) {
        if (strlen(path)+11>=MAX_QPATH) return NULL;
        Com_sprintf(id,sizeof(id),"oqmat/%s.n.png",path+9);
        if (ri.FS_FileExists(id)) return NULL;
    }
    // Stock and custom weapons already have a dedicated material provider.
    if (group==LM_GUN) return NULL;
    mf|=IMGFLAG_NOSCALE;
#else
    if (tr.reliefBytes+8*count>48*1024*1024 || !Q_stricmpn(path,"ova/ql/",7)) return NULL;
#endif
    if (flags&IMGFLAG_CLAMPTOEDGE) mf|=IMGFLAG_CLAMPTOEDGE;
    for (i=0;i<count;i++) if (pic[i*4+3]!=255) return NULL;
    if (kind==LM_UNKNOWN) kind=LM_Class(path);
    key=LM_Hash(pic,count*4,2166136261u);
    check=LM_Hash((const byte *)path,(int)strlen(path),key);
    Com_sprintf(file,sizeof(file),"cache/materials/lm3-%x-%x-%x-%x-%x.bin",key,check,w,h,16*group+kind);
#ifdef LEGACY_OQ
    hit=ri.FS_ReadCacheFile(file,&raw)==bytes+4;
#else
    hit=ri.FS_ReadRendererCache(file,&raw,bytes+4)==bytes+4;
#endif
    if (hit) {
        unsigned stored;
        memcpy(&stored,raw,4);
        hit=stored==LM_Hash((byte*)raw+4,bytes,check);
    }
    if (!hit) {
        if (raw) LM_Free(raw,1);
        raw=ri.Malloc(bytes+4);
        if (!raw) return NULL;
        data=(byte *)raw+4;
        LM_Bake(data,pic,w,h,group,kind);
        check=LM_Hash(data,bytes,check);
        memcpy(raw,&check,4);
#ifdef LEGACY_OQ
        ri.FS_WriteCacheFile(file,raw,bytes+4);
#else
        ri.FS_WriteRendererCache(file,raw,bytes+4);
#endif
    } else tr.legacyHits++;
    data=(byte *)raw+4;
    src=R_CreateImage(name,path,data,w,h,flags);
    Com_sprintf(id,sizeof(id),"*legacy_n%d",tr.numImages);
#ifndef LEGACY_OQ
    if(group==LM_WORLD && !(flags&IMGFLAG_CLAMPTOEDGE) && (kind==LM_STONE || kind==LM_CONCRETE)) {
        int valleys=0;
        for(i=0;i<count;i++)valleys+=data[4*count+4*i+3]<=243;
        src->reliefHeight=valleys>count/128 && valleys<count/5;
    }
#endif
    n=R_CreateImage(id,NULL,data+4*count,w,h,mf);
    Com_sprintf(id,sizeof(id),"*legacy_m%d",tr.numImages);
    p=R_CreateImage(id,NULL,data+8*count,w,h,mf);
    tr.legacyBytes+=11*count;
    tr.legacyCount++;
    tr.legacyGroups[group]++;
#ifdef LEGACY_OQ
    src->oqNormal=n;src->oqOrmh=p;
    tr.oqReliefBytes+=11*count;
    tr.oqReliefCount++;
#else
    src->reliefNormal=n;src->reliefPbr=p;
    tr.reliefBytes+=8*count;
    tr.reliefCount++;
    if (group==LM_SKIN) tr.reliefPlayers++;
#endif
    LM_Free(raw,hit);
    return src;
}
