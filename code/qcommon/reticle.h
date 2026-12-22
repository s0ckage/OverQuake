/* SPDX-License-Identifier: MIT
 * Local reticle profiles. No file lookups, commands, userinfo or network data.
 * Profile P stores bounded fixed-point triples, then two separate bit planes.
 * A 28 x 28 plane fits in a 256 byte VM cvar including its terminator. */
#ifndef LOCAL_RETICLE_H
#define LOCAL_RETICLE_H
enum {
    A_Draw,
    A_Pattern,
    A_Scale,
    A_Length,
    A_Thickness,
    A_Gap,
    A_T,
    A_InnerAlpha,
    A_Dot,
    A_DotSize,
    A_DotAlpha,
    A_Outline,
    A_OutlineThickness,
    A_OutlineAlpha,
    A_Red,
    A_Green,
    A_Blue,
    A_EdgeRed,
    A_EdgeGreen,
    A_EdgeBlue,
    A_COUNT
};
typedef struct { const char *key, *initial; int factor; float hi, lo; } aimRule;
static const aimRule aimRules[]={
    {"cg_drawCrosshair","1",1,1,0},
    {"cg_crosshairPattern","0",1,1,0},
    {"cg_crosshairScale","1",1,4,1},
    {"cg_crosshairLength","6",1,32,0},
    {"cg_crosshairThickness","2",1,12,1},
    {"cg_crosshairGap","4",1,32,0},
    {"cg_crosshairT","0",1,1,0},
    {"cg_crosshairInnerAlpha","1",100,1,0},
    {"cg_crosshairDot","0",1,1,0},
    {"cg_crosshairDotSize","2",1,12,1},
    {"cg_crosshairDotAlpha","1",100,1,0},
    {"cg_crosshairOutline","1",1,1,0},
    {"cg_crosshairOutlineThickness","1",1,4,1},
    {"cg_crosshairOutlineAlpha","0.8",100,1,0},
    {"cg_crosshairRed","1",255,1,0},
    {"cg_crosshairGreen","1",255,1,0},
    {"cg_crosshairBlue","1",255,1,0},
    {"cg_crosshairEdgeRed","0",255,1,0},
    {"cg_crosshairEdgeGreen","0",255,1,0},
    {"cg_crosshairEdgeBlue","0",255,1,0},
};
#define AIM_BITS 196
#define AIM_BYTES (2+3*A_COUNT)
static int Aim_Nibble(int c) {
    if(c>='0' && c<='9')return c-'0';
    if(c>='a' && c<='f')return 10+c-'a';
    if(c>='A' && c<='F')return 10+c-'A';
    return -1;
}
static float Aim_Limit(int idx,float v) {
    if(!(v>=aimRules[idx].lo))return aimRules[idx].lo;
    if(v>aimRules[idx].hi)return aimRules[idx].hi;
    return aimRules[idx].factor==1 ? (int)(v+.5f) : v;
}
static void Aim_Pack(const float *v,char *code){
    int i,n;
    const char *hex="0123456789abcdef";
    code[0]='P';
    for(i=0;i<A_COUNT;i++){
        n=(int)(Aim_Limit(i,v[i])*aimRules[i].factor+.5f);
        code[1+i*3]=hex[n>>8];code[2+i*3]=hex[(n>>4)&15];code[3+i*3]=hex[n&15];
    }
    code[AIM_BYTES-1]=0;
}
#ifdef AIM_CLIENT
static int Aim_Weapon(int weapon,float *values){
    static char previous[AIM_BYTES];
    static float cached[A_COUNT];
    char text[256];
    int i,h,l,m;
    if(weapon<1 || weapon>14)return 0;
    trap_Cvar_VariableStringBuffer(va("cg_aimProfile%d",weapon),text,sizeof(text));
    if(text[0]!='P' || strlen(text)!=AIM_BYTES-1)return 0;
    if(strcmp(previous,text)){
        previous[0]=0;
        for(i=0;i<A_COUNT;i++){
            h=Aim_Nibble(text[1+i*3]);m=Aim_Nibble(text[2+i*3]);l=Aim_Nibble(text[3+i*3]);
            if(h<0 || m<0 || l<0)return 0;
            cached[i]=Aim_Limit(i,(float)(h*256+m*16+l)/aimRules[i].factor);
        }
        Q_strncpyz(previous,text,sizeof(previous));
    }
    memcpy(values,cached,sizeof(cached));
    return weapon;
}
#else
static float Aim_Value(int i){
    char value[128];
    trap_Cvar_VariableStringBuffer(aimRules[i].key,value,sizeof(value));
    return Aim_Limit(i,atof(*value?value:aimRules[i].initial));
}
static void Aim_Assign(int weapon,int reset){
    int i;
    float values[A_COUNT];
    char code[AIM_BYTES],bits[256],name[48];
    if(weapon<1 || weapon>14)return;
    code[0]='P';
    for(i=0;i<A_COUNT;i++){
        float value=Aim_Value(i);
#ifdef AIM_OQ
        if(i>=A_Red && i<=A_EdgeBlue){
            float rgb[3];
            trap_Cvar_VariableStringBuffer(i<A_EdgeRed?"cg_crosshairRGB":"cg_crosshairOutlineRGB",bits,sizeof(bits));
            CH_ParseRGB(bits,rgb);
            value=rgb[(i-A_Red)%3];
        }
#endif
        values[i]=value;
    }
    Aim_Pack(values,code);
    for(i=0;i<3;i++){
        const char *key=i==0?"cg_aimProfile":i==1?"cg_aimFill":"cg_aimFrame";
        Com_sprintf(name,sizeof(name),"%s%d",key,weapon);
        trap_Cvar_Register(NULL,name,"",AIM_ARCHIVE);
        trap_Cvar_VariableStringBuffer(va("%s0",key),bits,sizeof(bits));
        trap_Cvar_Set(name,reset?"":i==0?code:bits);
    }
}
#endif

typedef struct {int x,y,w,frame;} aimRun;
typedef struct { int count; aimRun spans[392]; } aimStencil;
/* Collapse each row into non-overlapping runs and cache the current pair. */
static const aimStencil *Aim_Stencil(int weapon){
    static char last[2][AIM_BITS+1];
    static aimStencil drawn;
    char bits[2][256];
    int plane,row,col,k,bit,first,value,any=0,state,previous;
    aimRun *r;
    trap_Cvar_VariableStringBuffer(va("cg_aimFill%d",weapon),bits[0],256);
    trap_Cvar_VariableStringBuffer(va("cg_aimFrame%d",weapon),bits[1],256);
    if(!strcmp(last[0],bits[0]) && !strcmp(last[1],bits[1]))return drawn.count?&drawn:NULL;
    drawn.count=0;last[0][0]=last[1][0]=0;
    for(plane=0;plane<2;plane++){
        if(strlen(bits[plane])!=AIM_BITS)return NULL;
        for(k=0;k<AIM_BITS;k++)if(Aim_Nibble(bits[plane][k])<0)return NULL;
    }
    for(row=0;row<28;row++){
        first=0;previous=0;
        for(col=0;col<=28;col++){
            state=0;
            if(col<28){
                k=7*row+col/4;bit=8>>(col%4);
                value=Aim_Nibble(bits[0][k])&bit;
                state=value?1:(Aim_Nibble(bits[1][k])&bit)?2:0;
                if(value)any=1;
            }
            if(state==previous)continue;
            if(previous){
                if(drawn.count>=280){drawn.count=0;return NULL;}
                r=&drawn.spans[drawn.count++];
                r->x=first-14;r->y=row-14;r->w=col-first;r->frame=previous==2;
            }
            previous=state;first=col;
        }
    }
    if(!any){drawn.count=0;return NULL;}
    for(plane=0;plane<2;plane++)Q_strncpyz(last[plane],bits[plane],AIM_BITS+1);
    return &drawn;
}
#endif
