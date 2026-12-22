/* Local-only recovery copies. A generated archive carries its own schema.
 * External autoexec remains user-owned: compare it to the saved original
 * before applying the compatibility rules on subsequent runs. */
#ifndef DEDICATED
#define CFG_STAMP "// OverQuake local config schema 1"
static qboolean cfgBackupFailed;
static qboolean cfgLegacyArchive;
static qboolean cfgOldAutoexec;

static FILE *Cfg_Local(const char *name,const char *mode) {
    return Sys_FOpen(FS_BuildOSPath(Cvar_VariableString("fs_homepath"),FS_GetCurrentGameDir(),name),mode);
}
static qboolean Cfg_Equals(FILE *a, FILE *b) {
    byte left[4096],right[4096];
    size_t n;
    rewind(a);rewind(b);
    do {
        n=fread(left,1,sizeof(left),a);
        if (n!=fread(right,1,sizeof(right),b) || memcmp(left,right,n)) return qfalse;
    } while(n);
    return feof(a) && feof(b) && !ferror(a) && !ferror(b);
}
static qboolean Cfg_Original(const char *name,qboolean archive) {
    char save[MAX_QPATH],line[128],block[4096];
    FILE *in=Cfg_Local(name,"rb"), *out;
    qboolean ok=qfalse;
    if (!in) return qfalse;
    if (archive && fgets(line,sizeof(line),in) && !strncmp(line,CFG_STAMP,strlen(CFG_STAMP))) {
        fclose(in);
        return qfalse;
    }
    Com_sprintf(save,sizeof(save),"%s.oq-v1.bak",name);
    out=Cfg_Local(save,"rb");
    if(!out && !archive && !cfgLegacyArchive){
        FILE *current=Cfg_Local(QZCONFIG_CFG,"rb");
        if(current){fclose(current);fclose(in);return qfalse;}
    }
    if (!out) {
        size_t n;
        rewind(in);
        out=Cfg_Local(save,"wbx");
        if (out) {
            while((n=fread(block,1,sizeof(block),in))!=0)
                if (fwrite(block,1,n,out)!=n) break;
            if (fclose(out)==0) out=Cfg_Local(save,"rb");
            else out=NULL;
        }
    }
    if (out) {
        ok=Cfg_Equals(in,out);
        fclose(out);
    }
    fclose(in);
    if (archive && !ok) {
        cfgBackupFailed=qtrue;
        Com_Printf("Config backup conflict for %s, automatic write disabled\n",name);
    }
    if (ok) Com_DPrintf("Legacy settings saved in %s\n",save);
    return ok;
}
static void Cfg_Prepare(void) {
    if (Cvar_VariableIntegerValue("dedicated")) return;
    cfgBackupFailed=cfgLegacyArchive=cfgOldAutoexec=qfalse;
    cfgLegacyArchive=Cfg_Original(QZCONFIG_CFG,qtrue);
    if (Cfg_Original(REPCONFIG_CFG,qtrue)) cfgLegacyArchive=qtrue;
    cfgOldAutoexec=Cfg_Original("autoexec.cfg",qfalse);
    if (cfgLegacyArchive || cfgOldAutoexec)
        Com_Printf("OverQuake settings v1: archive %s, autoexec %s, originals in *.oq-v1.bak\n",
            cfgLegacyArchive?"migrating":"current",cfgOldAutoexec?"legacy":"unchanged");
}
static qboolean Cfg_Protected(const char *name,qboolean external) {
    static const char *const reserved[]={
        "gfxProfile","oq_launcherQuality","oq_graphicsSchema","oq_lastQuality","oq_lastBackend",
        "cg_marks","cg_wallSparks","cg_muzzleFlash","cg_shadows","cg_bloodDecals","cg_impactMarkTime","cvar_restart","resetall"
    };
    int i;
    if (external && Gfx_PrivateKey(name)) return qtrue;
    for (i=0;i<ARRAY_LEN(reserved);i++) if(!Q_stricmp(name,reserved[i]))return qtrue;
    if(!Q_stricmpn(name,"r_",2)) {
        static const char *const display[]={"r_mode","r_customwidth","r_customheight","r_fullscreen","r_displayRefresh",
          "r_swapInterval","r_lowLatency","r_customaspect","r_displayIndex","r_windowedMode",
          "r_windowedWidth","r_windowedHeight","r_maxQueuedFrames","r_latencyStats","r_renderScale",
          "r_vkPresentMode","r_vkSwapInterval","r_vkLowLatency","r_vkReflex","r_vsync"};
        for(i=0;i<ARRAY_LEN(display);i++)if(!Q_stricmp(name,display[i]))return external;
        return qtrue;
    }
    return external && (!Q_stricmp(name,"oq_graphicsProfile") || !Q_stricmpn(name,"cg_hud",6) || !Q_stricmpn(name,"cg_oqHud",8) ||
        !Q_stricmpn(name,"ch_",3) || !Q_stricmpn(name,"ui_",3) || !Q_stricmpn(name,"oq_hud",6) ||
        !Q_stricmp(name,"cg_draw2D") || !Q_stricmp(name,"loadhud") || !Q_stricmp(name,"cl_renderer"));
}
/* Tokenize a bounded command without disturbing Cmd_Argv in its caller. */
static char *Cfg_Word(char *s,char *end,char *word,int cap) {
    int len=0,quote;
    while(s<end && (unsigned char)*s<=32)s++;
    quote=s<end && *s=='"';
    if(quote)s++;
    while(s<end && (quote?*s!='"':(unsigned char)*s>32)){
        if(len+1<cap)word[len++]=*s;
        s++;
    }
    if(quote && s<end)s++;
    word[len]=0;
    return s;
}
static void Cfg_Filter(char *s,char *end,qboolean external,int depth,qboolean console) {
    while(s<end) {
        char verb[64],key[128],*e,*tail,*body;
        qboolean quoted=qfalse;
        while(s<end && ((unsigned char)*s<=32 || *s==';'))s++;
        if(s==end)return;
        for(e=s;e<end;e++) {
            if(*e=='\n'||*e=='\r'||(!quoted && *e==';')) break;
            if(*e=='"')quoted=!quoted;
            if(!quoted && *e=='/' && e+1<end && e[1]=='/')break;
        }
        tail=Cfg_Word(s,e,verb,sizeof(verb));
        body=Cfg_Word(tail,e,key,sizeof(key));
        if(console) {
            qboolean setter=!Q_stricmp(verb,"set") || !Q_stricmp(verb,"seta") ||
                !Q_stricmp(verb,"setu") || !Q_stricmp(verb,"sets");
            const char *setting=setter ? key : verb;
            if(Gfx_PrivateKey(setting)) memset(s,' ',e-s);
            else if(!quoted && *key && (!setter || body<e)) Gfx_ConsoleImport(setting);
        } else if(depth>6 || quoted || Cfg_Protected(verb,external) ||
           ((!Q_stricmp(verb,"set") || !Q_stricmp(verb,"seta") || !Q_stricmp(verb,"setu") ||
             !Q_stricmp(verb,"sets") || !Q_stricmp(verb,"toggle") || !Q_stricmp(verb,"reset") ||
             !Q_stricmp(verb,"cycle") || !Q_stricmp(verb,"inc") || !Q_stricmp(verb,"dec")) &&
            Cfg_Protected(key,external))) {
            memset(s,' ',e-s);
        } else if(!Q_stricmp(verb,"bind") || !Q_stricmp(verb,"alias") || !Q_stricmp(verb,"delay")) {
            char *stop=e;
            while(body<stop && (unsigned char)*body<=32)body++;
            while(stop>body && (unsigned char)stop[-1]<=32)stop--;
            if(stop-body>=2 && *body=='"' && stop[-1]=='"'){body++;stop--;}
            Cfg_Filter(body,stop,qtrue,depth+1,qfalse);
        } else if(!Q_stricmp(verb,"exec") || !Q_stricmp(verb,"execq") || !Q_stricmp(verb,"vstr")){
            memset(s,' ',tail-s);
            memcpy(s,!Q_stricmp(verb,"vstr")?"xVar":"xCfg",4);
        }
        if(e<end && *e=='/')while(e<end && *e!='\n' && *e!='\r')e++;
        s=e<end?e+1:end;
    }
}
static void Cfg_FilterText(char *text,qboolean external){
    char *p=text;
    qboolean quoted=qfalse;
    /* Preserve quoted strings and line breaks while making block comments
     * whitespace. Otherwise a commented prefix can hide the real command. */
    while (*p) {
        if (*p=='\n' || *p=='\r') quoted=qfalse;
        if (*p=='"') quoted=!quoted;
        if (!quoted && p[0]=='/' && p[1]=='/') {
            p+=strcspn(p,"\r\n");
        } else if (!quoted && p[0]=='/' && p[1]=='*') {
            char *end=strstr(p+2,"*/");
            end=end ? end+2 : p+strlen(p);
            while (p<end) {
                if (*p!='\r' && *p!='\n') *p=' ';
                ++p;
            }
        } else ++p;
    }
    Cfg_Filter(text,p,external,0,qfalse);
}

void Com_FilterOldFile(const char *name, char *text,qboolean nested) {
    if(nested || (cfgOldAutoexec && !Q_stricmp(name,"autoexec.cfg")) ||
       !Q_stricmp(name,"oq-import.cfg"))Cfg_FilterText(text,qtrue);
    else if(cfgLegacyArchive && (!Q_stricmp(name,QZCONFIG_CFG) || !Q_stricmp(name,REPCONFIG_CFG)))
        Cfg_FilterText(text,qfalse);
    else if(com_fullyInitialized && com_dedicated && !com_dedicated->integer && !com_gameRestarting &&
            !Q_stricmp(COM_GetExtension(name),"cfg") && Q_stricmp(name,"default.cfg"))
        Cfg_Filter(text,text+strlen(text),qfalse,0,qtrue);
}
#endif
