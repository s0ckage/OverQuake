/* Sole owner of named profile values. Menu, command line and launcher use the
 * same transaction. No timing, network, gameplay, resolution or HUD cvars. */
#ifndef DEDICATED
#define GFX_ID "oq_graphicsProfile"
#define GFX_SCHEMA "oq_graphicsSchema"
#define GFX_REQUEST "oq_launcherQuality"
#define GFX_LAST "oq_lastQuality"
#define GFX_BACKEND "oq_lastBackend"
#define GFX_VERSION "5"
enum { GFX_CUSTOM, GFX_NORMAL, GFX_COMPETITIVE, GFX_CINEMA, GFX_VISIBILITY, GFX_BALANCED };
enum { GFX_VK=1, GFX_GL2=2, GFX_GL1=4, GFX_ALL=7 };
typedef struct {
    const char *name;
    int paths;
    const char *competitive, *normal, *cinema;
} gfxOption_t;
static const gfxOption_t gfxOptions[] = {
    { "cg_wallSparks", GFX_ALL, "0", "1", "1" },
    { "r_neatWeapons", GFX_ALL, "1", "1", "1" },
    { "r_intensity", GFX_ALL, "1", "1", "1" },
    { "r_nomip", GFX_VK|GFX_GL1, "0", "0", "0" },
    { "r_picmip", GFX_ALL, "16", "0", "0" },
    { "r_lodbias", GFX_ALL, "-1", "-2", "-2" },
    { "r_ignorehwgamma", GFX_ALL, "1", "1", "1" },
    { "r_gamma", GFX_ALL, "1.45", "1.38", "1.32" },
    { "r_mapOverBrightBits", GFX_ALL, "2", "2", "2" },
    { "r_overBrightBits", GFX_ALL, "1", "1", "1" },
    { "r_vertexLight", GFX_ALL, "0", "0", "0" },
    { "r_fastsky", GFX_ALL, "0", "0", "0" },
    { "r_ext_texture_filter_anisotropic", GFX_ALL, "1", "1", "1" },
    { "r_ext_max_anisotropy", GFX_ALL, "8", "8", "16" },
    { "r_ext_multisample", GFX_VK|GFX_GL1, "0", "0", "8" },
    { "r_ext_framebuffer_multisample", GFX_GL2, "0", "0", "8" },
    { "r_fbo", GFX_VK|GFX_GL1, "1", "1", "1" },
    { "r_ext_framebuffer_object", GFX_GL2, "1", "1", "1" },
    { "r_dynamicLight", GFX_ALL, "1", "1", "1" },
    { "cg_muzzleFlash", GFX_ALL, "0", "1", "1" },
    { "cg_marks", GFX_ALL, "0", "1", "1" },
    { "r_hdr", GFX_VK, "0", "2", "2" },
    { "r_hdr", GFX_GL2, "0", "1", "1" },
    /* Named profiles use one bloom path. Keep the fallback for Custom configs. */
    { "r_bloom", GFX_VK|GFX_GL1, "0", "0", "0" },
    { "r_bloom_threshold", GFX_VK|GFX_GL1, "", "", "" },
    { "r_bloom_intensity", GFX_VK|GFX_GL1, "", "", "" },
    { "r_flares", GFX_ALL, "0", "1", "1" },
    { "r_postProcess", GFX_GL2, "0", "1", "1" },
    { "r_depthPrepass", GFX_GL2, "0", "1", "1" },
    { "r_toneMap", GFX_GL2, "0", "1", "1" },
    { "r_autoExposure", GFX_GL2, "0", "0", "0" },
    { "r_cameraExposure", GFX_GL2, "0", "0", "0" },
    { "r_ssao", GFX_GL2, "0", "1", "1" },
    { "r_drawSunRays", GFX_GL2, "0", "1", "1" },
    { "r_normalMapping", GFX_GL2, "0", "1", "1" },
    { "r_specularMapping", GFX_GL2, "0", "1", "1" },
    { "r_deluxeMapping", GFX_GL2, "0", "1", "1" },
    { "r_parallaxMapping", GFX_GL2, "0", "0", "1" },
    { "r_vkDepthOfField", GFX_VK, "0", "1", "1" },
    { "r_vkScreenSpaceReflections", GFX_VK, "0", "1", "1" },
    { "r_vkSSAO", GFX_VK, "0", "1", "1" },
    { "r_vkSunRays", GFX_VK, "0", "1", "1" },
    { "r_depthOfFieldStrength", GFX_VK, "16", "20", "35" },
    { "r_dofFocusDistance", GFX_VK, "960", "660", "340" },
    { "r_dofTransitionDistance", GFX_VK, "1150", "920", "1220" },
    { "r_screenSpaceReflectionStrength", GFX_VK, "28", "38", "66" },
    { "r_ssaoStrength", GFX_VK, "22", "28", "100" },
    { "r_sunRayStrength", GFX_VK, "25", "32", "65" },
    { "r_flareStrength", GFX_VK, "22", "26", "70" },
    { "r_cinemaStrength", GFX_VK, "60", "72", "100" },
    { "r_colorGrade", GFX_VK, "0", "3", "4" },
    { "r_oqScene", GFX_VK, "0", "1", "1" },
    { "r_oqMaterials", GFX_VK, "0", "1", "1" },
    { "r_enablePostProcess", GFX_VK, "0", "1", "1" },
    { "r_enableBloom", GFX_VK, "0", "1", "1" },
    { "r_oqDirectRaw", GFX_VK, "0", "0", "0" },
    { "r_enableColorCorrect", GFX_VK, "1", "1", "1" },
    { "r_contrast", GFX_VK, "0.92", "0.92", "0.92" },
    { "r_bloomBrightThreshold", GFX_VK, "1", "1", "0.88" },
    { "r_bloomIntensity", GFX_VK, "0.14", "0.15", "0.16" },
    { "r_bloomSceneIntensity", GFX_VK, "1", "1", "1" },
    { "r_bloomSceneSaturation", GFX_VK, "1", "1", "1" },
    { "r_bloomSaturation", GFX_VK, "0.8", "0.8", "0.8" },
    { "r_oqFXAA", GFX_VK, "0", "1", "1" },
    { "r_oqContactShadows", GFX_VK, "0", "18", "34" },
    { "r_dlightMode", GFX_VK, "2", "2", "2" },
    /* Keep the historical slot for renderer-specific Custom snapshots only. */
    { "r_mapGreyScale", GFX_ALL, "", "", "" },
    /* Append to preserve the signatures of existing per-renderer saves. */
    { "r_ext_supersample", GFX_GL1|GFX_VK, "0", "0", "0" },
    { "r_enablePostProcess", GFX_GL1|GFX_GL2, "0", "1", "1" },
    { "r_enableBloom", GFX_GL1|GFX_GL2, "0", "1", "1" },
    { "r_enableColorCorrect", GFX_GL1|GFX_GL2, "1", "1", "1" },
    /* GL compatibility passes expose the same controls as the Vulkan pass. */
    { "r_contrast", GFX_GL1|GFX_GL2, "0.9", "1", "1" },
    { "r_bloomBrightThreshold", GFX_GL1|GFX_GL2, "1", "0.25", "0.25" },
    { "r_bloomSceneIntensity", GFX_GL1|GFX_GL2, "0.2", "1", "1" },
    { "r_oqWeaponLight", GFX_VK, "0", "0.46", "0.68" },
    { "r_oqNatural", GFX_VK, "0", "1", "1" },
    { "r_oqSoftLightmaps", GFX_VK, "-1", "0", "0" },
    { "r_adaptiveSharpening", GFX_VK, "0", "0", "1" },
    { "r_normalMapping", GFX_VK, "0", "1", "1" },
    { "r_specularMapping", GFX_VK, "0", "1", "1" },
    { "r_motionBlurStrength", GFX_VK, "0", "0", "24" },
};
static int Gfx_Backend(void) {
    const cvar_t *renderer=Cvar_Find("cl_renderer");
    const char *s=renderer ? (renderer->latchedString ? renderer->latchedString : renderer->string) : "opengl1";
    if (!Q_stricmp(s,"opengl2") || !Q_stricmp(s,"gl2")) return GFX_GL2;
    if (!Q_stricmp(s,"opengl") || !Q_stricmp(s,"opengl1") || !Q_stricmp(s,"gl1")) return GFX_GL1;
    return GFX_VK;
}
static const char *Gfx_Value(const gfxOption_t *o, int id, int path) {
    if (!*o->normal) return "";
    /* Preserve the previous Competitive column as Balanced. Only the
     * FPS profile suppresses the optional rendering and lighting passes. */
    /* Visibility keeps bright lighting without temporal blur or reflected
     * detail obscuring silhouettes. Normal retains depth and materials. */
    if (id==GFX_BALANCED && !Q_stricmp(o->name,"r_picmip")) return "1";
    if (id==GFX_VISIBILITY && !Q_stricmp(o->name,"r_cinemaStrength")) return "60";
    if (id==GFX_VISIBILITY || id==GFX_NORMAL) {
        if (!Q_stricmp(o->name,"r_vkMotionBlur") || !Q_stricmp(o->name,"r_motionBlur") ||
            !Q_stricmp(o->name,"r_motionBlurStrength") || !Q_stricmp(o->name,"r_vkDepthOfField") ||
            !Q_stricmp(o->name,"r_depthOfField") || !Q_stricmp(o->name,"r_vkDepthHaze") ||
            !Q_stricmp(o->name,"r_depthHaze")) return "0";
        if (id==GFX_VISIBILITY && (!Q_stricmp(o->name,"r_vkScreenSpaceReflections") ||
            !Q_stricmp(o->name,"r_screenSpaceReflections") || !Q_stricmp(o->name,"r_flares") ||
            !Q_stricmp(o->name,"r_vkSunRays") || !Q_stricmp(o->name,"r_drawSunRays") ||
            !Q_stricmp(o->name,"r_vkSSAO") || !Q_stricmp(o->name,"r_ssao") ||
            !Q_stricmp(o->name,"r_oqContactShadows") || !Q_stricmp(o->name,"r_vkContactShadows"))) return "0";
    }
    if (id==GFX_COMPETITIVE) {
        if (!Q_stricmp(o->name,"r_lodbias")) return "0";
        if (!Q_stricmp(o->name,"r_ext_max_anisotropy")) return "1";
        if (!Q_stricmp(o->name,"r_contrast")) return "1";
        if (!Q_stricmp(o->name,"r_fastsky")) return "1";
        if (!Q_stricmp(o->name,"r_neatWeapons") ||
            !Q_stricmp(o->name,"r_ext_texture_filter_anisotropic") ||
            !Q_stricmp(o->name,"r_dynamicLight") || !Q_stricmp(o->name,"r_dlightMode") ||
            !Q_stricmp(o->name,"r_enableColorCorrect") || !Q_stricmp(o->name,"r_vkHalfDof") ||
            !Q_stricmp(o->name,"r_fbo") || !Q_stricmp(o->name,"r_ext_framebuffer_object")) return "0";
        return o->competitive;
    }
    /* The Vulkan depth pass is single-sampled, even on the Cinema preset. */
    if (path==GFX_VK && !Q_stricmp(o->name,"r_ext_multisample")) return "0";
    if (id==GFX_VISIBILITY || id==GFX_BALANCED) {
        if (!Q_stricmp(o->name,"r_picmip")) return "2";
        if (path==GFX_VK && !Q_stricmp(o->name,"r_hdr")) return "1";
        if (!Q_stricmp(o->name,"r_gamma")) return "1.25";
        if (!Q_stricmp(o->name,"r_mapOverBrightBits") || !Q_stricmp(o->name,"r_overBrightBits")) return "3";
        if (!Q_stricmp(o->name,"r_contrast")) return "0.9";
        if (!Q_stricmp(o->name,"r_bloomSceneIntensity")) return "0.4";
        if (!Q_stricmp(o->name,"r_enablePostProcess") || !Q_stricmp(o->name,"r_enableColorCorrect") ||
            !Q_stricmp(o->name,"r_enableBloom") || !Q_stricmp(o->name,"r_bloomBrightThreshold")) return "1";
    }
    return id==GFX_BALANCED ? o->competitive : id==GFX_CINEMA ? o->cinema : o->normal;
}
static int Gfx_Id(const char *s) {
    if (!Q_stricmp(s,"match") || !Q_stricmp(s,"competitive")) return GFX_COMPETITIVE;
    if (!Q_stricmp(s,"online") || !Q_stricmp(s,"normal")) return GFX_NORMAL;
    if (!Q_stricmp(s,"balanced")) return GFX_BALANCED;
    if (!Q_stricmp(s,"cinema")) return GFX_CINEMA;
    if (!Q_stricmp(s,"visibility") || !Q_stricmp(s,"visual")) return GFX_VISIBILITY;
    if (!Q_stricmp(s,"custom")) return GFX_CUSTOM;
    if (*s>='0' && *s<='5' && !s[1]) return *s-'0';
    return -1;
}
/* Archived with the local hardware config, never executed as a script.
 * Use a separate slot per renderer. The version and ordered option names
 * identify the format so a changed option list cannot shift the values. */
static const cvar_t *Gfx_Slot(int path) {
    const char *name=path==GFX_GL2 ? GFX_ID "_customGL2" :
                     path==GFX_GL1 ? GFX_ID "_customGL1" : GFX_ID "_customVK";
    /* Registration marks the archive dirty, even for an existing cvar.
     * A read during config saving must not schedule another save. */
    const cvar_t *slot=Cvar_Find(name);
    if (slot && (slot->flags & CVAR_ARCHIVE) && !(slot->flags & CVAR_USER_CREATED)) return slot;
    return Cvar_Get(name,"",CVAR_ARCHIVE);
}

static unsigned Gfx_Signature(int path, int count) {
    unsigned h=1;
    int i;
    for (i=0;i<count;i++) {
        const char *s=gfxOptions[i].name;
        if (!(gfxOptions[i].paths & path)) continue;
        do { h=h*33u+(unsigned char)*s; } while (*s++);
    }
    return h;
}

/* Profile state belongs to this installation. Import visual cvars from
 * ordinary console scripts without accepting somebody else's saved slots. */
static qboolean Gfx_PrivateKey(const char *key) {
    return !Q_stricmpn(key,GFX_ID,sizeof(GFX_ID)-1) || !Q_stricmp(key,GFX_REQUEST) ||
        !Q_stricmp(key,GFX_SCHEMA) || !Q_stricmp(key,GFX_LAST) || !Q_stricmp(key,GFX_BACKEND) ||
        !Q_stricmp(key,"oq_appliedImport") || !Q_stricmp(key,"ova_pendingImportPicmip");
}

static void Gfx_SaveCustom(int path) {
    char data[960];
    int i;
    const cvar_t *slot;
    if (!path) return;
    slot=Gfx_Slot(path);
    Com_sprintf(data,sizeof(data),"%u",Gfx_Signature(path,ARRAY_LEN(gfxOptions)));
    for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
        const gfxOption_t *o=gfxOptions+i;
        const cvar_t *v;
        const char *value;
        if (!(o->paths & path)) continue;
        v=Cvar_Find(o->name);
        value=v ? (v->latchedString ? v->latchedString : v->string) : "";
        if (*value && (!Q_isanumber(value) || strspn(value,"0123456789.+-eE")!=strlen(value))) return;
        if (strlen(data)+strlen(value)+2>sizeof(data)) return;
        Q_strcat(data,sizeof(data),",");
        Q_strcat(data,sizeof(data),value);
    }
    if (strcmp(slot->string,data)) Cvar_Set(slot->name,data);
}

static qboolean Gfx_ReadCustom(int path, char *data, int size, const char **values) {
    const char *p=Gfx_Slot(path)->string;
    char *next;
    int i, count=ARRAY_LEN(gfxOptions);
    if (!*p || strlen(p)>=(size_t)size) return qfalse;
    Q_strncpyz(data,p,size);
    next=strchr(data,',');
    if (!next) return qfalse;
    *next++=0;
    if (strcmp(data,va("%u",Gfx_Signature(path,count)))) {
        /* Earlier profiles stored only the prefix. Never shift user values. */
        static const int savedCounts[]={80,78,77,74,71,67,66};
        for (i=0;i<ARRAY_LEN(savedCounts);i++) {
            count=savedCounts[i];
            if (!strcmp(data,va("%u",Gfx_Signature(path,count)))) break;
        }
        if (i==ARRAY_LEN(savedCounts)) return qfalse;
    }
    for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
        if (!(gfxOptions[i].paths & path)) continue;
        if (i>=count) { values[i]=gfxOptions[i].normal; continue; }
        if (!next) return qfalse;
        p=next;
        next=strchr(next,',');
        if (next) *next++=0;
        if (*p && (!Q_isanumber(p) || strspn(p,"0123456789.+-eE")!=strlen(p))) return qfalse;
        values[i]=p;
    }
    return !next;
}

static qboolean gfxApplying;
static void Gfx_CheckCustom(void);
/* A manual change only marks state here. The existing archive path or a
 * subsequent preset change captures the complete per-renderer snapshot. */
void Com_GraphicsEdited(const cvar_t *var) {
    int i,id,path;
    if (!var || gfxApplying || !com_fullyInitialized || !com_dedicated || com_dedicated->integer) return;
    if (Q_stricmpn(var->name,"r_",2) && Q_stricmpn(var->name,"cg_",3)) return;
    id=Cvar_VariableIntegerValue(GFX_ID);
    if (id<=GFX_CUSTOM || id>GFX_BALANCED) return;
    path=Cvar_VariableIntegerValue(GFX_BACKEND);
    for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
        const gfxOption_t *opt=&gfxOptions[i];
        if (*opt->normal && (opt->paths & path) && !Q_stricmp(var->name,opt->name)) {
            const char *val=var->latchedString ? var->latchedString : var->string;
            if (atof(val)!=atof(Gfx_Value(opt,id,path))) Cvar_Set(GFX_ID,"0");
            return;
        }
    }
}
static void Gfx_Apply(int id, qboolean startup) {
    int i, path=Gfx_Backend();
    int previous=Cvar_VariableIntegerValue(GFX_BACKEND);
    char data[960];
    const char *values[ARRAY_LEN(gfxOptions)];
    if (id<0 || id>GFX_BALANCED) return;
    if (!startup && Cvar_VariableIntegerValue(GFX_ID)==GFX_CUSTOM) Gfx_SaveCustom(previous);
    gfxApplying=qtrue;
    if (startup && Cvar_VariableIntegerValue(GFX_ID)==GFX_CUSTOM &&
        Cvar_VariableIntegerValue(GFX_SCHEMA)>=1 &&
        previous && !*Gfx_Slot(previous)->string)
        Gfx_SaveCustom(previous);
    /* Debug views suppress the reflection pass even with valid scene depth.
     * Never serialize these switches in a portable Custom slot. */
    if (id==GFX_CINEMA && path==GFX_VK) {
        if (Cvar_VariableIntegerValue("r_fullbright")) Cvar_SetLatched("r_fullbright","0");
        if (Cvar_VariableIntegerValue("r_lightmap")) Cvar_SetLatched("r_lightmap","0");
    }
    /* GL profiles do not serialize bloom intensity. Recover a disabled
     * slider on activation without changing the existing custom slot layout. */
    if (path!=GFX_VK && id!=GFX_CUSTOM && id!=GFX_COMPETITIVE &&
        Cvar_VariableValue("r_bloomIntensity")==0)
        Cvar_SetLatched("r_bloomIntensity","0.15");
    if (id!=GFX_CUSTOM ||
        ((startup || Cvar_VariableIntegerValue(GFX_ID)!=GFX_CUSTOM || path!=previous) &&
         Gfx_ReadCustom(path,data,sizeof(data),values))) {
        for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
            const gfxOption_t *o=gfxOptions+i;
            const char *v;
            if (!(o->paths & path)) continue;
            v=id==GFX_CUSTOM ? values[i] : Gfx_Value(o,id,path);
            if (!*v) continue;
            if (startup) {
                /* Pre-registration values must not replace the renderer's
                 * factory defaults. Otherwise ARCHIVE_ND forgets this value. */
                if (Cvar_Flags(o->name)==CVAR_NONEXISTENT) Cvar_SetLatched(o->name,v);
                else Cvar_Set(o->name,v);
                if (id==GFX_CUSTOM) Com_StartupVariable(o->name);
            } else {
                Cvar_SetLatched(o->name,v);
            }
        }
    }
    gfxApplying=qfalse;
    Cvar_Set(GFX_ID,va("%d",id));
    Cvar_Set(GFX_BACKEND,va("%d",path));
    Com_Printf("Graphics profile %d (renderer %d)\n",id,path);
}
/* On an explicit import, merge into the last edits for this renderer.
 * This runs before the first visual assignment, never on a profile click. */
static void Gfx_ConsoleImport(const char *key) {
    int i, path;
    if (Q_stricmpn(key,"r_",2) && Q_stricmpn(key,"cg_",3)) return;
    if (Cvar_VariableIntegerValue(GFX_ID)<=GFX_CUSTOM) return;
    path=Gfx_Backend();
    for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
        if (*gfxOptions[i].normal && (gfxOptions[i].paths & path) && !Q_stricmp(key,gfxOptions[i].name)) {
            Gfx_Apply(GFX_CUSTOM,qfalse);
            return;
        }
    }
}

static void Gfx_Command(void) {
    if (Cmd_Argc()==2) Gfx_Apply(Gfx_Id(Cmd_Argv(1)),qfalse);
}
static void Gfx_Startup(void) {
    cvar_t *schema=Cvar_Get(GFX_SCHEMA,"0",CVAR_ARCHIVE);
    cvar_t *profile=Cvar_Get(GFX_ID,"-1",CVAR_ARCHIVE);
    cvar_t *last=Cvar_Get(GFX_LAST,"-1",CVAR_ARCHIVE);
    cvar_t *backend=Cvar_Get(GFX_BACKEND,"0",CVAR_ARCHIVE);
    const char *request=Cvar_VariableString(GFX_REQUEST);
    qboolean force=(*request=='!');
    int requested=Gfx_Id(request+force);
    int id=Gfx_Id(profile->string);
    qboolean migrate=schema->integer<atoi(GFX_VERSION);
    Cmd_AddCommand("gfxProfile",Gfx_Command);
    if (id<0 || (schema->integer<1 && id==GFX_CUSTOM)) {
        id=GFX_CINEMA;
        migrate=qtrue;
    }
    /* The archived slot includes factory defaults which ARCHIVE_ND omits
     * from the ordinary config. Never replace that slot with a partial set. */
    if (requested>=0 && (force || requested!=last->integer) &&
        !(migrate && !force && requested==GFX_CUSTOM)) {
        id=requested;
        Gfx_Apply(id,qtrue);
    } else if (migrate || id!=GFX_CUSTOM || backend->integer!=Gfx_Backend() || *Gfx_Slot(Gfx_Backend())->string) {
        Gfx_Apply(id,qtrue);
    }
    if (requested>=0) Cvar_Set(GFX_LAST,va("%d",requested));
    if (migrate) Cvar_Set(GFX_SCHEMA,GFX_VERSION);
    Cvar_Set(GFX_REQUEST,"");
}
/* Only run at archive writes, never in the draw or input path. Compare
 * latched values so changing a video option immediately becomes Custom. */
static void Gfx_CheckCustom(void) {
    int id=Cvar_VariableIntegerValue(GFX_ID);
    int path=Cvar_VariableIntegerValue(GFX_BACKEND);
    int i;
    if (id==GFX_CUSTOM) {
        Gfx_SaveCustom(path);
        return;
    }
    if (id<0 || id>GFX_BALANCED || !path) return;
    for (i=0;i<ARRAY_LEN(gfxOptions);i++) {
        const gfxOption_t *o=gfxOptions+i;
        if (!*o->normal || !(o->paths & path)) continue;
        {
            char current[64];
            Cvar_LatchedVariableStringBuffer(o->name,current,sizeof(current));
            if (!current[0]) continue;
            if (atof(current)!=atof(Gfx_Value(o,id,path))) {
                Com_DPrintf("Graphics custom: %s=%s\n",o->name,current);
                Cvar_Set(GFX_ID,"0");
                Gfx_SaveCustom(path);
                return;
            }
        }
    }
}
#endif
