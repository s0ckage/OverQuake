// SPDX-License-Identifier: GPL-2.0-or-later
// Demo-only OVA-style highlight controls on top of Quake Zero's QL snapshot reader.
#define OQ_EVENTS 4096
#define OQ_BINS 480
static int CL_DemoPos(void);
static void CL_DemoSeek(int pos);
static struct {
    int count, hits, pick, jumped, match[OQ_EVENTS], left, right, stage, start, end, mode;
    char names[MAX_CLIENTS][32], filter[48], file[MAX_QPATH];
    struct { int time, mine, frag; char label[104]; } ev[OQ_EVENTS];
} oqrp;
static void OQ_Player(int cs,const char *s) {
    int id;
    if(cs<CS_PLAYERS || cs>=CS_PLAYERS+MAX_CLIENTS)return;
    id=cs-CS_PLAYERS;
    char *p;
    if(strlen(s)>=MAX_INFO_STRING)return;
    if(*s=='"')s++;
    p=oqrp.names[id];
    Q_strncpyz(p,Info_ValueForKey(s,"n"),32);
    Q_CleanStr(p);
    for(;*p;p++)if(*p=='"' || *p==';'||*p=='\\'||*p=='^'||*p=='%')*p='_';
}
static const char *OQ_Name(int i) {
    if(i<0||i>=MAX_CLIENTS)return "world";
    return oqrp.names[i][0]?oqrp.names[i]:va("player%d",i);
}
static void OQ_LogEvent(int t,int pov,entityState_t *es) {
    static const char *mod[]={"other","shotgun","gauntlet","machinegun","grenade","grenade splash","rocket","rocket splash","plasma","plasma splash","railgun","lightning","bfg","bfg splash","water","slime","lava","crush","telefrag","fall","suicide","laser","hurt","nail","chaingun","mine","kamikaze","juiced","grapple","switch","thaw","discharge","hmg","rail headshot"};
    int k=es->otherEntityNum2,v=es->otherEntityNum,m=es->eventParm,i=oqrp.count;
    if(i>=OQ_EVENTS || v<0 || v>=MAX_CLIENTS || m==29 || m==30)return;
    oqrp.ev[i].time=t;
    oqrp.ev[i].mine=(k==pov);
    oqrp.ev[i].frag=(k!=v && k>=0 && k<MAX_CLIENTS);
    Com_sprintf(oqrp.ev[i].label,sizeof(oqrp.ev[i].label),"%.30s  /  %s  /  %.30s",OQ_Name(k),(unsigned)m<ARRAY_LEN(mod)?mod[m]:"other",OQ_Name(v));
    oqrp.count++;
}
static int OQ_Pre(void){return 1000*(int)Com_Clamp(0,30,Cvar_VariableIntegerValue("oq_pre"));}
static int OQ_Post(void){return 1000*(int)Com_Clamp(1,30,Cvar_VariableIntegerValue("oq_post"));}
static int OQ_Time(int i){return oqrp.ev[oqrp.match[i]].time;}
static void OQ_Status(void) {
    int i=oqrp.pick;
    Cvar_Set("oq_filter",oqrp.filter);
    Cvar_Set("oq_range",va("%d %d",oqrp.left,oqrp.right));
    Cvar_Set("oq_event",i<0?"No matches":va("%d/%d    %d:%02d.%03d    %s",i+1,oqrp.hits,OQ_Time(i)/60000,OQ_Time(i)/1000%60,OQ_Time(i)%1000,oqrp.ev[oqrp.match[i]].label));
    Cvar_Set("oq_focus",va("%i",i<0?-1:OQ_Time(i)));
    Cvar_Set("oq_group",oqrp.mode==0?"Frags":oqrp.mode==1?"My frags":"All deaths");
}
static int OQ_Nearest(int ms) {
    int l=0,h=oqrp.hits;
    if(!h)return -1;
    while(l<h){int m=(l+h)/2;if(OQ_Time(m)<ms)l=m+1;else h=m;}
    if(l && (l==oqrp.hits || ms-OQ_Time(l-1)<OQ_Time(l)-ms))l--;
    return l;
}
static void OQ_Index(int now) {
    int i,len=MAX(1,Cvar_VariableIntegerValue("cl_demoLength"));
    char bins[OQ_BINS+1];
    memset(bins,'0',OQ_BINS);bins[OQ_BINS]=0;
    oqrp.hits=oqrp.jumped=0;
    for(i=0;i<oqrp.count;i++) {
        int b;
        if(oqrp.mode!=2 && !oqrp.ev[i].frag)continue;
        if(oqrp.mode==1 && !oqrp.ev[i].mine)continue;
        if(*oqrp.filter && !Q_stristr(oqrp.ev[i].label,oqrp.filter))continue;
        oqrp.match[oqrp.hits++]=i;
        b=(int)Com_Clamp(0,OQ_BINS-1,oqrp.ev[i].time*(float)(OQ_BINS-1)/len);
        bins[b]='1';
    }
    oqrp.pick=OQ_Nearest(now);
    Cvar_Set("oq_markers",bins);
    OQ_Status();
}
static void OQ_NewDemo(void) {
    memset(&oqrp,0,sizeof(oqrp));oqrp.left=oqrp.right=-1;
    Cvar_Set("oq_typing","0");Cvar_Set("oq_render","0");Cvar_Set("oq_result","");
}
static void OQ_Range(int *a,int *b) {
    int t=oqrp.pick<0?CL_DemoPos():OQ_Time(oqrp.pick);
    *a=oqrp.left>=0?oqrp.left:MAX(0,t-OQ_Pre());
    *b=oqrp.right>=0?oqrp.right:MIN(Cvar_VariableIntegerValue("cl_demoLength"),t+OQ_Post());
}
static void OQ_Action(void) {
    const char *op=Cmd_Argv(1);
    int now,i,a,b;
    if(!clc.demoplaying || clc.state!=CA_ACTIVE || CL_VideoRecording() || oqrp.stage==1 || oqrp.stage==2)return;
    oqrp.stage=0;
    now=CL_DemoPos();
    if(!Q_stricmp(op,"filter")){
        Q_strncpyz(oqrp.filter,Cmd_ArgsFrom(2),sizeof(oqrp.filter));OQ_Index(now);
    }else if(!Q_stricmp(op,"type")){
        Cvar_Set("oq_typing","1");oqrp.filter[0]=0;OQ_Index(now);
    }else if(!Q_stricmp(op,"group")){
        oqrp.mode=Cmd_Argc()>2?(int)Com_Clamp(0,2,atoi(Cmd_Argv(2))):(oqrp.mode+1)%3;OQ_Index(now);
    }else if(!Q_stricmp(op,"pre")||!Q_stricmp(op,"post")){
        if(!Q_stricmp(op,"pre"))Cvar_Set("oq_pre",va("%d",(int)Com_Clamp(0,30,OQ_Pre()/1000+atoi(Cmd_Argv(2)))));
        else Cvar_Set("oq_post",va("%d",(int)Com_Clamp(1,30,OQ_Post()/1000+atoi(Cmd_Argv(2)))));
    }else if(!Q_stricmp(op,"in"))oqrp.left=now;
    else if(!Q_stricmp(op,"out"))oqrp.right=now;
    else if(!Q_stricmp(op,"reset"))oqrp.left=oqrp.right=-1;
    else if(!Q_stricmp(op,"mp4")||!Q_stricmp(op,"play")){
        OQ_Range(&a,&b);
        if(b<=a+80){Cvar_Set("oq_result","Check IN / OUT");return;}
        if(!Q_stricmp(op,"mp4")){
            qtime_t dt;Com_RealTime(&dt);
            for(i=0;i<1000;i++){
                Com_sprintf(oqrp.file,sizeof(oqrp.file),"videos/oq-%04d%02d%02d-%02d%02d%02d-%03d.mp4",dt.tm_year+1900,dt.tm_mon+1,dt.tm_mday,dt.tm_hour,dt.tm_min,dt.tm_sec,i);
                if(!FS_FileExists(oqrp.file))break;
            }
            if(i==1000)return;
            oqrp.stage=1;Cvar_Set("oq_render","1");
        }else oqrp.stage=3;
        oqrp.start=a;oqrp.end=b;
        Cvar_Set("cl_freezeDemo","0");Cvar_Set("timescale","1");
        clc.aviVideoFrameRemainder=clc.aviSoundFrameRemainder=0;
        CL_DemoSeek(a);
    }else if(oqrp.hits){
        if(!Q_stricmp(op,"nearest"))i=OQ_Nearest(atoi(Cmd_Argv(2)));
        else if(!Q_stricmp(op,"next"))i=(!oqrp.jumped && OQ_Time(oqrp.pick)>now)?oqrp.pick:(oqrp.pick+1)%oqrp.hits;
        else if(!Q_stricmp(op,"prev"))i=(!oqrp.jumped && OQ_Time(oqrp.pick)<now)?oqrp.pick:(oqrp.pick+oqrp.hits-1)%oqrp.hits;
        else if(!Q_stricmp(op,"goto"))i=(int)Com_Clamp(0,oqrp.hits-1,atoi(Cmd_Argv(2))-1);
        else return;
        oqrp.pick=i;oqrp.jumped=1;
        CL_DemoSeek(MAX(0,OQ_Time(i)-OQ_Pre()));
    }
    OQ_Status();
    Com_Printf("OQ replay %s | %s | %s | range %s\n",op,Cvar_VariableString("oq_group"),Cvar_VariableString("oq_event"),Cvar_VariableString("oq_range"));
}
qboolean OQ_SearchKey(int key) {
    int n;
    if(!clc.demoplaying || !Cvar_VariableIntegerValue("oq_typing"))return qfalse;
    n=(int)strlen(oqrp.filter);
    if(key==K_ESCAPE || key==K_ENTER || key==K_KP_ENTER || key==K_MOUSE1){
        Cvar_Set("oq_typing","0");
        if(key==K_ESCAPE)oqrp.filter[0]=0;
    }else if(key==K_BACKSPACE && n)oqrp.filter[n-1]=0;
    else if(n<sizeof(oqrp.filter)-1 && ((key>='a'&&key<='z')||(key>='0'&&key<='9')||key==' '||key=='_'||key=='-')){
        oqrp.filter[n]=(char)key;oqrp.filter[n+1]=0;
    }
    OQ_Index(CL_DemoPos());return qtrue;
}
static void OQ_ClipFrame(void) {
    int now;
    if(!oqrp.stage)return;
    if(!clc.demoplaying){
        if(!demoSeekRestart){oqrp.stage=0;Cvar_Set("oq_render","0");}
        return;
    }
    if(clc.state!=CA_ACTIVE||demoSeekTarget>=0)return;
    now=CL_DemoPos();
    if(oqrp.stage==1 && now>=oqrp.start){
        if(CL_VideoRecordTo(oqrp.file)){
            oqrp.stage=2;
            Com_Printf("OQ clip %d to %d ms -> %s\n",now,oqrp.end,oqrp.file);
        }else{
            Cvar_Set("oq_result","MP4 unavailable - check FFmpeg");oqrp.stage=0;Cvar_Set("oq_render","0");
        }
    }else if(oqrp.stage==2 && (now>=oqrp.end || !CL_VideoRecording())){
        CL_StopVideo_f();Cvar_Set("oq_render","0");
        Cvar_Set("oq_result",CL_VideoLastOk()?oqrp.file:"MP4 failed - see log");
        Com_Printf("OQ clip result %s\n",Cvar_VariableString("oq_result"));oqrp.stage=0;
    }else if(oqrp.stage==3 && now>=oqrp.end){
        Cvar_Set("cl_freezeDemo","1");oqrp.stage=0;
    }
}
