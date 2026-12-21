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
    {1,"Damage","cg_receivedDamage",0,1,1,0},
    {1,"Damage size","cg_receivedDamageSize",8,40,2,0},
    {1,"Damage alpha","cg_receivedDamageAlpha",0,100,5,1},
    {1,"Damage ms","cg_receivedDamageDuration",150,2000,50,0},
    {1,"Damage travel","cg_receivedDamageTravel",0,120,5,0},
    {1,"Healing","cg_vampHeal",0,1,1,0},
    {1,"Healing size","cg_vampHealSize",8,40,2,0},
    {1,"Healing alpha","cg_vampHealAlpha",0,100,5,1},
    {1,"Healing ms","cg_vampHealDuration",150,2000,50,0},
    {1,"Healing travel","cg_vampHealTravel",0,120,5,0},
    {2,"Custom","cg_crosshairStyle",0,1,1,0},
    {2,"QL shape","cg_drawCrosshair",0,29,1,0},
    {2,"Use RGB","cg_crosshairUseRGB",0,1,1,0},
    {2,"Palette","cg_crosshairColor",1,26,1,0},
    {2,"Size","cg_crosshairSize",1,100,1,0},
    {2,"Health color","cg_crosshairHealth",0,1,1,0},
    {2,"Fill alpha","cg_crosshairInnerAlpha",0,100,5,1},
    {2,"Outline","cg_crosshairOutline",0,1,1,0},
    {2,"Edge alpha","cg_crosshairOutlineAlpha",0,100,5,1},
    {2,"Thickness","cg_crosshairOutlineThickness",0,100,5,1},
    {2,"Edge color","cg_crosshairOutlineRGB",0,7,1,0},
    {2,"Fill color","cg_crosshairRGB",0,7,1,0},
    {2,"Offset X","cg_crosshairX",-320,320,1,0},
    {2,"Offset Y","cg_crosshairY",-240,240,1,0},
};
#define LIVE_COUNT (sizeof(liveOptions)/sizeof(liveOptions[0]))
static char liveSaved[LIVE_COUNT][64];
static int liveDirty[LIVE_COUNT];
static void Live_Snapshot(void){
    int i;
    for(i=0;i<LIVE_COUNT;i++){
        trap_Cvar_VariableStringBuffer(liveOptions[i].key,liveSaved[i],64);
        liveDirty[i]=0;
    }
}
static void Live_Cancel(void){
    int i;
    for(i=0;i<LIVE_COUNT;i++)if(liveDirty[i])trap_Cvar_Set(liveOptions[i].key,liveSaved[i]);
}
static const char *liveColors[]={"0x000000FF","0xFFFFFFFF","0x00FFFFFF","0xFF3030FF","0x30FF40FF","0xFFE000FF","0xFF00FFFF","0x3070FFFF"};
static const char *liveNames[]={"Black","White","Cyan","Red","Green","Yellow","Pink","Blue"};
static int Live_Value(int i){
    const liveOpt_t *opt=&liveOptions[i];
    char b[64];int j;
    trap_Cvar_VariableStringBuffer(opt->key,b,sizeof(b));
    if(opt->hi==7){
        for(j=0;j<8;j++)if(!Q_stricmp(b,liveColors[j]))return j;
        return -1;
    }
    return (int)floor(atof(b)*(opt->percent?100:1)+0.5f);
}
static const char *Live_Text(int i){
    const liveOpt_t *opt=&liveOptions[i];
    int n=Live_Value(i);
    if(opt->hi==7)return va("%s  %s",opt->label,n<0?"Custom":liveNames[n]);
    if(opt->hi==1)return va("%s  %s",opt->label,n?"On":"Off");
    return va("%s  %d%s",opt->label,n,opt->percent?"%":"");
}
static void Live_Adjust(int i,int dir){
    const liveOpt_t *opt=&liveOptions[i];
    int n=Live_Value(i)+dir*opt->step;
    if(n>opt->hi)n=opt->lo;
    if(n<opt->lo)n=opt->hi;
    trap_Cvar_Set(opt->key,opt->hi==7?liveColors[n]:opt->percent?va("%.2f",n*.01f):va("%d",n));
    liveDirty[i]=1;
    if(i==19 || i==21 || !Q_stricmp(opt->key,"cg_crosshairRGB")){
        if(i==19) {trap_Cvar_Set("cg_crosshairStyle","0");liveDirty[18]=1;}
        if(i!=19){trap_Cvar_Set("cg_crosshairUseRGB",i==21?"0":"1");liveDirty[20]=1;}
    }
}
