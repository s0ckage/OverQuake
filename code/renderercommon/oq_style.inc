/* Resolve cosmetic variants from the same skin and reticle resources the
 * current filesystem permits. No extra PK3s or exceptions to Pure checks.
 * This runs on registration only. The renderer owns all resulting handles. */
static byte *OQ_LoadRGBA(const char *path, int *w, int *h) {
    byte *pic = NULL;
#ifdef OQ_STYLE_GL2
    GLenum format = GL_RGBA8;
    int mips = 0;
    R_LoadImage(path, &pic, w, h, &format, &mips);
    if (pic && format != GL_RGBA8) { ri.Free(pic); return NULL; }
#else
    R_LoadImage(path, &pic, w, h);
#endif
    if (pic && (*w < 1 || *h < 1 || *w > 8192 || *h > 8192)) {
        ri.Free(pic);
        return NULL;
    }
    return pic;
}

static qhandle_t OQ_StyleImage(const char *key, byte *pic, int w, int h, int lighting) {
    image_t *image;
    int flags = IMGFLAG_NOLIGHTSCALE | IMGFLAG_NO_COMPRESSION;
    flags |= lighting == LIGHTMAP_2D ? IMGFLAG_CLAMPTOEDGE : IMGFLAG_MIPMAP;
#ifdef OQ_STYLE_GL2
    image = R_CreateImage(key, pic, w, h, IMGTYPE_COLORALPHA, flags, GL_RGBA8);
#else
    image = R_CreateImage(key, NULL, pic, w, h, flags | IMGFLAG_NOSCALE);
#endif
    ri.Free(pic);
    return image ? RE_RegisterShaderFromImage(key, lighting, image, qfalse) : 0;
}

static int OQ_SkinSource(const char *name, char *source) {
    static const char *const suffix[] = { "_oqdual.skin", "_oqtex.skin", "_fb.skin" };
    int i;
    if (Q_stricmpn(name, "models/players/", 15)) return 0;
    for (i = 0; i < 3; ++i) {
        int base = (int)strlen(name) - (int)strlen(suffix[i]);
        if (base < 16 || Q_stricmp(name + base, suffix[i])) continue;
        if (base + (int)sizeof("_bright.skin") > MAX_QPATH) return 0;
        memcpy(source, name, base);
        memcpy(source + base, "_bright.skin", sizeof("_bright.skin"));
        return i + 1;
    }
    return 0;
}

static shader_t *OQ_StyleSurface(const char *path, int style) {
    char key[MAX_QPATH], stem[MAX_QPATH];
    shader_t *found;
    qhandle_t handle;
    int i, width, height;
    byte *pic;
    if (Q_stricmpn(path, "models/players/", 15) || strlen(path) >= MAX_QPATH)
        return R_FindShader(path, LIGHTMAP_NONE, qtrue);
    /* Preserve the original skin's surface list. Use the same local material
     * for all body parts, including those with a different UV layout. */
    if (style == 1) {
        found = R_FindShader("oq/playerTwoTone", LIGHTMAP_NONE, qtrue);
        return found && !found->defaultShader ? found : R_FindShader(path, LIGHTMAP_NONE, qtrue);
    }
    COM_StripExtension(path, stem, sizeof(stem));
    Com_sprintf(key, sizeof(key), "*oqskin%d/%s", style, stem + 15);
    found = R_FindShaderByName(key);
    if (found && found != tr.defaultShader) return found;
    pic = OQ_LoadRGBA(path, &width, &height);
    if (!pic) return R_FindShader(path, LIGHTMAP_NONE, qtrue);
    for (i = 0; i < width * height; ++i) {
        byte *p = pic + i * 4;
        int lum = (77*p[0] + 150*p[1] + 29*p[2] + 128) >> 8;
        p[0] = p[1] = p[2] = style == 2 ? 88 + lum * 167 / 255 : 255;
        p[3] = 255;
    }
    handle = OQ_StyleImage(key, pic, width, height, LIGHTMAP_NONE);
    return handle ? R_GetShaderByHandle(handle) : R_FindShader(path, LIGHTMAP_NONE, qtrue);
}

/* Alpha masks for classic crosshairs. Separate the outline from the fill so
 * changing transparency cannot expose a second solid crosshair underneath. */
qhandle_t OQ_CrosshairMask(const char *name) {
    shader_t *found;
    char path[MAX_QPATH];
    const char *p = name + 8;
    int id, radius, w, h, x, y, i, any = 0;
    byte *pic;
    if (*p < '1' || *p > '9') return 0;
    id = *p++ - '0';
    if (*p >= '0' && *p <= '9') id = 10 * id + *p++ - '0';
    if (*p++ != '_' || *p < '0' || *p > '8' || p[1]) return 0;
    radius = *p - '0';
    found = R_FindShaderByName(name);
    if (found && found != tr.defaultShader) return found->index;
    Com_sprintf(path, sizeof(path), "gfx/2d/crosshair%d", id);
    pic = OQ_LoadRGBA(path, &w, &h);
    if (!pic) return 0;
    if (w > 1024 || h > 1024) { ri.Free(pic); return 0; }
    for (i = 0; i < w*h; ++i) {
        byte *q = pic + i*4;
        int lum = (77*q[0] + 150*q[1] + 29*q[2] + 128) >> 8;
        q[0] = lum*q[3] / 255;
        any |= q[0];
    }
    if (!any) for (i = 0; i < w*h; ++i) pic[4*i] = pic[4*i+3];
    if (radius) {
        for (y = 0; y < h; ++y) for (x = 0; x < w; ++x) {
            byte peak = 0;
            for (i=x-radius; i<=x+radius; ++i)
                if ((unsigned)i < (unsigned)w && pic[(y*w+i)*4] > peak) peak = pic[(y*w+i)*4];
            pic[4*(y*w+x)+1] = peak;
        }
        for (y = 0; y < h; ++y) for (x = 0; x < w; ++x) {
            byte peak = 0;
            for (i=y-radius; i<=y+radius; ++i)
                if ((unsigned)i < (unsigned)h && pic[(i*w+x)*4+1] > peak) peak = pic[(i*w+x)*4+1];
            pic[4*(y*w+x)+3] = peak - pic[4*(y*w+x)];
        }
    }
    for (i = 0; i < w*h; ++i) {
        byte *q = pic + i*4;
        if (!radius) q[3] = q[0];
        q[0] = q[1] = q[2] = 255;
    }
    return OQ_StyleImage(name, pic, w, h, LIGHTMAP_2D);
}
