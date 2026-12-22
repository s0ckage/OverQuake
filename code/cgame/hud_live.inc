/* These controls edit the same variables as the in-game settings.
 * Cancel restores only controls touched in this editor session. */
typedef struct {int page;const char *label,*key;int lo,hi,step,percent;} liveOpt_t;
static const liveOpt_t liveOptions[]={
    {1,"Warmup","cg_showWarmup",0,1,1,0},
    {1,"Pre-round","cg_showPreRound",0,1,1,0},
    {1,"Team overlay","cg_drawTeamOverlay",0,2,1,0},
    {1,"Weapon bar","cg_weaponBar",0,4,1,0},
    {1,"All weapons","cg_drawFullWeaponBar",0,1,1,0},
    {1,"Bar X","cg_barX",-640,640,5,0},
    {1,"Bar Y","cg_barY",-480,480,5,0},
    {1,"Team size","cg_drawTeamOverlaySize",12,22,1,1},
    {3,"Damage","cg_receivedDamage",0,1,1,0},
    {3,"Damage size","cg_receivedDamageSize",8,40,2,0},
    {3,"Damage alpha","cg_receivedDamageAlpha",0,100,5,1},
    {3,"Damage ms","cg_receivedDamageDuration",150,2000,50,0},
    {3,"Damage travel","cg_receivedDamageTravel",0,120,5,0},
    {3,"Healing","cg_vampHeal",0,1,1,0},
    {3,"Healing size","cg_vampHealSize",8,40,2,0},
    {3,"Healing alpha","cg_vampHealAlpha",0,100,5,1},
    {3,"Healing ms","cg_vampHealDuration",150,2000,50,0},
    {3,"Healing travel","cg_vampHealTravel",0,120,5,0},
    {3,"Damage X","cg_receivedDamageX",0,640,1,0},
    {3,"Damage Y","cg_receivedDamageY",0,480,1,0},
    {3,"Heal X","cg_vampHealX",0,640,1,0},
    {3,"Heal Y","cg_vampHealY",0,480,1,0},
};
#define AIM_OQ
#include "../qcommon/crosshair.h"
#define LIVE_COUNT (sizeof(liveOptions)/sizeof(liveOptions[0]))
#define AIM_CLIENT
#include "../qcommon/reticle.h"
static char liveSaved[LIVE_COUNT][64];
static int liveDirty[LIVE_COUNT];
static const char *aimFields[]={"Enabled","Local PNG","Pixel scale","Length","Thickness","Gap","T shape","Fill opacity","Center dot","Dot size","Dot opacity","Outline","Edge width","Edge opacity","Fill red","Fill green","Fill blue","Edge red","Edge green","Edge blue"};
static const char *aimSlots[]={"Global","Gauntlet","Machine Gun","Shotgun","Grenade","Rocket","Lightning","Railgun","Plasma","BFG","Grapple","Nailgun","Proximity","Chaingun"
#ifdef AIM_OQ
,"HMG"
#endif
};
static int liveWeapon;
static const char *aimLane[]={"cg_aimProfile","cg_aimFill","cg_aimFrame"};
static char liveGlobal[A_COUNT][64],liveOverride[15][3][256];
static int liveTouched[A_COUNT],liveModified[15];
int CG_HudAimWeapon(void){return liveWeapon;}
static const char *Live_AimKey(int i){
#ifdef AIM_OQ
    if(i>=A_Red)return i<A_EdgeRed?"cg_crosshairRGB":"cg_crosshairOutlineRGB";
#endif
    return aimRules[i].key;
}
static void Live_Snapshot(void){
    int i,k;
    for(i=0;i<LIVE_COUNT;i++){
        trap_Cvar_VariableStringBuffer(liveOptions[i].key,liveSaved[i],64);
        liveDirty[i]=0;
    }
    for(i=0;i<A_COUNT;i++){
        trap_Cvar_VariableStringBuffer(Live_AimKey(i),liveGlobal[i],64);
        liveTouched[i]=0;
    }
    for(i=1;i<sizeof(aimSlots)/sizeof(aimSlots[0]);i++){
        for(k=0;k<3;k++)
            trap_Cvar_VariableStringBuffer(va("%s%d",aimLane[k],i),liveOverride[i][k],256);
        liveModified[i]=0;
    }
    liveWeapon=0;
}
static void Live_Cancel(void){
    int i,k;
    for(i=0;i<LIVE_COUNT;i++)if(liveDirty[i])trap_Cvar_Set(liveOptions[i].key,liveSaved[i]);
    for(i=0;i<A_COUNT;i++)if(liveTouched[i])trap_Cvar_Set(Live_AimKey(i),liveGlobal[i]);
    for(i=1;i<sizeof(aimSlots)/sizeof(aimSlots[0]);i++)if(liveModified[i])
        for(k=0;k<3;k++)trap_Cvar_Set(va("%s%d",aimLane[k],i),liveOverride[i][k]);
}
static int Live_Value(int i){
    const liveOpt_t *opt=&liveOptions[i];
    char b[64];
    trap_Cvar_VariableStringBuffer(opt->key,b,sizeof(b));
    return (int)floor(atof(b)*(opt->percent?100:1)+0.5f);
}
static const char *Live_Text(int i){
    const liveOpt_t *opt=&liveOptions[i];
    int n=Live_Value(i);
    if(opt->hi==1)return va("%s  %s",opt->label,n?"On":"Off");
    return va("%s  %d%s",opt->label,n,opt->percent?"%":"");
}
static void Live_Adjust(int i,int dir){
    const liveOpt_t *opt=&liveOptions[i];
    int n=Live_Value(i)+dir*opt->step;
    if(n>opt->hi)n=opt->lo;
    if(n<opt->lo)n=opt->hi;
    trap_Cvar_Set(opt->key,opt->percent?va("%.2f",n*.01f):va("%d",n));
    liveDirty[i]=1;
}
static int Live_ReadAim(float *v){
    int i;
    char text[96];
    if(Aim_Weapon(liveWeapon,v))return 1;
    for(i=0;i<A_COUNT;i++){
        trap_Cvar_VariableStringBuffer(Live_AimKey(i),text,sizeof(text));
#ifdef AIM_OQ
        if(i==A_Red||i==A_EdgeRed){
            CH_ParseRGB(text,v+i);
            i+=2;continue;
        }
#endif
        v[i]=Aim_Limit(i,atof(text[0]?text:aimRules[i].initial));
    }
    return 0;
}
static void Live_AimGlobal(int i,float *v){
#ifdef AIM_OQ
    if(i>=A_Red){
        int k=i<A_EdgeRed?A_Red:A_EdgeRed;
        trap_Cvar_Set(Live_AimKey(k),va("0x%02x%02x%02xFF",(int)(v[k]*255+.5f),(int)(v[k+1]*255+.5f),(int)(v[k+2]*255+.5f)));
    }else
#endif
    trap_Cvar_Set(Live_AimKey(i),va("%.6f",v[i]));
    liveTouched[i]=1;
}
#define AIM_PICK A_COUNT
#define AIM_INHERIT (A_COUNT+1)
static void Live_ChangeAim(int i,int dir){
    int n,k,active;
    float v[A_COUNT];
    char text[256];
    if(i==AIM_PICK){
        n=sizeof(aimSlots)/sizeof(aimSlots[0]);liveWeapon=(liveWeapon+n+dir)%n;return;
    }
    if(i==AIM_INHERIT){
        if(liveWeapon){
            for(k=0;k<3;k++)trap_Cvar_Set(va("%s%d",aimLane[k],liveWeapon),"");
            liveModified[liveWeapon]=1;
        }
        return;
    }
    if(i<0 || i>=A_COUNT)return;
    active=Live_ReadAim(v);
    n=(int)(v[i]*aimRules[i].factor+.5f)+dir;
    if(n>aimRules[i].hi*aimRules[i].factor)n=(int)aimRules[i].lo;
    if(n<aimRules[i].lo)n=(int)(aimRules[i].hi*aimRules[i].factor);
    v[i]=(float)n/aimRules[i].factor;
    if(i>=A_Red)v[i<A_EdgeRed?A_Draw:A_Outline]=1;
    if(!liveWeapon){
        Live_AimGlobal(i,v);
        if(i>=A_Red)Live_AimGlobal(i<A_EdgeRed?A_Draw:A_Outline,v);
        return;
    }
    if(!active)for(k=1;k<3;k++){
        trap_Cvar_VariableStringBuffer(va("%s0",aimLane[k]),text,sizeof(text));
        trap_Cvar_Set(va("%s%d",aimLane[k],liveWeapon),text);
    }
    Aim_Pack(v,text);
    trap_Cvar_Set(va("cg_aimProfile%d",liveWeapon),text);
    liveModified[liveWeapon]=1;
}
static int Live_AimVisible(int i,int colors,const float *v){
    if(colors)return i>=A_Red;
    if(i>=A_Red)return 0;
    return !v[A_Pattern] || !(i==A_T || i==A_Thickness || i==A_Length ||
        i==A_Gap || i==A_OutlineThickness || (i>=A_Dot && i<=A_DotAlpha));
}
static const char *Live_AimText(int i,const float *v){
    const aimRule *rule=&aimRules[i];
    int n=(int)(v[i]*rule->factor+.5f);
    if(rule->hi==1 && rule->factor==1)return va("%s  %s",aimFields[i],n?"On":"Off");
    return va("%s  %d%s",aimFields[i],n,rule->factor==100?"%":"");
}
