/* Live local scores on BSP47 panels. No dependency on a server extension. */
#define OQ_BOARD_PAGES 2
#define OQ_BOARD_CHARS 24
typedef struct {
    vec3_t center, normal, horizontal, vertical;
    float width, height;
    int page;
} oqBoard_t;
static oqBoard_t oqBoards[MAX_MAP_ADVERTISEMENTS];
static int oqBoardCount;
static qhandle_t oqBoardText;

void OQ_InitArenaBoards(void) {
    float coords[MAX_MAP_ADVERTISEMENTS*16];
    char shaders[MAX_MAP_ADVERTISEMENTS][MAX_QPATH];
    int count = 0, i, j;
    oqBoardCount = 0;
    oqBoardText = trap_R_RegisterShader("oq/boardText");
    memset(oqBoards, 0, sizeof(oqBoards));
    trap_Get_Advertisements(&count, coords, shaders);
    for (i = 0; i < count && i < MAX_MAP_ADVERTISEMENTS; ++i) {
        float *pts = coords + i * 16;
        vec3_t up = {0,0,1}, right, d;
        oqBoard_t ad;
        memset(&ad, 0, sizeof(ad));
        VectorCopy((pts + 12), ad.normal);
        if (!(VectorNormalize(ad.normal) > .001f)) continue;
        if (fabs(ad.normal[2]) > .99f) VectorSet(up, 0, 1, 0);
        CrossProduct(up, ad.normal, right);
        VectorNormalize(right);
        CrossProduct(ad.normal, right, up);
        for (j = 0; j < 4; ++j) VectorMA(ad.center, .25f, (pts + j*3), ad.center);
        for (j = 0; j < 4; ++j) {
            float w, h;
            VectorSubtract((pts + j*3), ad.center, d);
            w = 2 * fabs(DotProduct(d, right));
            h = 2 * fabs(DotProduct(d, up));
            if (j == 0 || w < ad.width) ad.width = w;
            if (j == 0 || h < ad.height) ad.height = h;
        }
        if (!(ad.width >= 8 && ad.height >= 8 && ad.width < 8192 && ad.height < 8192)) continue;
        VectorScale(right, ad.width, ad.horizontal);
        VectorScale(up, -ad.height, ad.vertical);
        oqBoards[oqBoardCount++] = ad;
    }
    if (oqBoardCount) CG_Printf("OverQuake: %d live arena panels loaded.\n", oqBoardCount);
}

/* One physical impact, one local panel. Snap-to-integer event positions and
 * recessed BSP backing brushes need a little depth tolerance. */
static qboolean BoardInputAllowed(int owner) {
    return cg_oqArenaDisplays.integer && oqBoardCount && cg.snap && !cg.demoPlayback &&
        owner == cg.clientNum && cg.snap->ps.clientNum == owner &&
        cg.snap->ps.pm_type != PM_SPECTATOR;
}

void CG_ArenaBoardHit(int owner, const vec3_t point, qboolean hitscan) {
    vec3_t start, ray;
    int i, found = -1;
    float closest = 6.0f;
    if (!BoardInputAllowed(owner)) return;
    VectorCopy(cg.predictedPlayerState.origin, start);
    start[2] += cg.predictedPlayerState.viewheight;
    VectorSubtract(point, start, ray);
    for (i = 0; i < oqBoardCount; ++i) {
        const oqBoard_t *ad = &oqBoards[i];
        vec3_t delta, eye;
        float gap;
        VectorSubtract(start, ad->center, eye);
        if (DotProduct(eye, ad->normal) <= 0 || ad->width < 1 || ad->height < 1) continue;
        if (hitscan) {
            /* Signs may be non-solid. Clip to the first panel along the
             * actual shot segment, never beyond an intervening wall. */
            float facing = -DotProduct(ray, ad->normal);
            if (facing < .001f) continue;
            gap = DotProduct(eye, ad->normal) / facing;
            /* Brush epsilon and two event snaps can stop a hit two units short. */
            if (gap >= closest || gap > 1.0f + 2.125f/facing) continue;
            VectorMA(eye, gap, ray, delta);
        } else {
            VectorSubtract(point, ad->center, delta);
            gap = fabs(DotProduct(delta, ad->normal));
            if (gap >= closest) continue;
        }
        if (fabs(DotProduct(delta, ad->horizontal)) > .5f * ad->width * ad->width ||
            fabs(DotProduct(delta, ad->vertical)) > .5f * ad->height * ad->height) continue;
        closest = gap;
        found = i;
    }
    if (cg_debugEvents.integer > 1)
        CG_Printf("Panel impact %d at %.0f %.0f %.0f\n", found, point[0], point[1], point[2]);
    if (found >= 0) oqBoards[found].page = (oqBoards[found].page + 1) % OQ_BOARD_PAGES;
}

/* A shotgun blast counts once. LG wall events have no reliable shooter on
 * every protocol. Trace the local shot centre with normal collision rules. */
void CG_ArenaBoardFire(const entityState_t *es) {
    const playerState_t *ps = &cg.predictedPlayerState;
    vec3_t start, forward, end;
    trace_t trace;
    if ((es->weapon != WP_SHOTGUN && es->weapon != WP_LIGHTNING) ||
        !BoardInputAllowed(es->number)) return;
    VectorCopy(ps->origin, start);
    start[2] += ps->viewheight;
    AngleVectors(ps->viewangles, forward, NULL, NULL);
    VectorMA(start, es->weapon == WP_LIGHTNING ? LIGHTNING_RANGE : 8192, forward, end);
    CG_Trace(&trace, start, NULL, NULL, end, cg.clientNum, MASK_SHOT);
    CG_ArenaBoardHit(es->number, trace.endpos, qtrue);
}

static void OQ_BoardQuad(const oqBoard_t *ad, polyVert_t *quad, float x, float y,
                          float w, float h, int ch, unsigned int rgb) {
    int j;
    for (j = 0; j < 4; ++j) {
        polyVert_t *v = quad + j;
        int col = (j == 1 || j == 2), row = (j >= 2);
        VectorMA(ad->center, ch ? .90f : .5f, ad->normal, v->xyz);
        VectorMA(v->xyz, x + col*w - .5f, ad->horizontal, v->xyz);
        VectorMA(v->xyz, y + row*h - .5f, ad->vertical, v->xyz);
        v->st[0] = ((ch & 15) + .025f + .95f * col) / 16;
        v->st[1] = ((ch >> 4) + .025f + .95f * row) / 8;
        v->modulate[0] = (byte)(rgb >> 16);
        v->modulate[1] = (byte)(rgb >> 8);
        v->modulate[2] = (byte)rgb;
        v->modulate[3] = 255;
    }
}

static void OQ_BoardText(const oqBoard_t *ad, const char *text, float y, float h, unsigned int color) {
    polyVert_t chars[OQ_BOARD_CHARS*4];
    int i, count = 0, n = (int)strlen(text);
    float w = .65f * h * ad->height / ad->width;
    if (n > OQ_BOARD_CHARS) n = OQ_BOARD_CHARS;
    if (w*n > .90f) { h *= .90f / (w*n); w = .90f / n; }
    for (i = 0; i < n; ++i) {
        if (text[i] == ' ') continue;
        OQ_BoardQuad(ad, chars + 4*count++, .5f + (i-.5f*n-.25f)*w, y-.5f*h, 1.5f*w, h,
                     (unsigned char)text[i] < 128 ? (unsigned char)text[i] : '?', color);
    }
    if (count) trap_R_AddPolysToScene(oqBoardText, 4, chars, count);
}

static void OQ_AddArenaBoards(void) {
    int i, secs;
    float sinX, cosX, sinY, cosY;
    if (!cg_oqArenaDisplays.integer || !oqBoardCount || !cg.snap) return;
    sinX = sin(DEG2RAD(cg.refdef.fov_x*.5f));
    cosX = cos(DEG2RAD(cg.refdef.fov_x*.5f));
    sinY = sin(DEG2RAD(cg.refdef.fov_y*.5f));
    cosY = cos(DEG2RAD(cg.refdef.fov_y*.5f));
    secs = (cg.time - cgs.levelStartTime)/1000;
    if (secs < 0) secs = 0;
    for (i = 0; i < oqBoardCount; ++i) {
        const oqBoard_t *ad = oqBoards + i;
        polyVert_t panel[8];
        vec3_t d;
        char title[48], value[48], footer[48];
        float r = .5f * (ad->width + ad->height), depth;
        VectorSubtract(ad->center, cg.refdef.vieworg, d);
        if (DotProduct(d, ad->normal) >= 0) continue;
        depth = DotProduct(d, cg.refdef.viewaxis[0]);
        if (depth < -r || fabs(DotProduct(d,cg.refdef.viewaxis[1])) * cosX - depth*sinX > r ||
            fabs(DotProduct(d,cg.refdef.viewaxis[2])) * cosY - depth*sinY > r) continue;
        OQ_BoardQuad(ad, panel, 0, 0, 1, .045f, 0, 0xf95d48);
        OQ_BoardQuad(ad, panel+4, 0, .045f, 1, .955f, 0, 0x101720);
        trap_R_AddPolysToScene(cgs.media.whiteShader, 4, panel, 2);
        Com_sprintf(footer, sizeof(footer), "TIME  %02d:%02d", secs/60, secs%60);
        if (ad->page == 1) {
            Q_strncpyz(title, cg.snap->ps.clientNum == cg.clientNum ? "YOUR SCORE" : "PLAYER SCORE", sizeof(title));
            Com_sprintf(value, sizeof(value), "%d", cg.snap->ps.persistant[PERS_SCORE]);
        } else {
            Q_strncpyz(title, "LIVE SCORE", sizeof(title));
            Com_sprintf(value, sizeof(value), "%d : %d", cgs.scores1 == SCORE_NOT_PRESENT ? 0 : cgs.scores1,
                        cgs.scores2 == SCORE_NOT_PRESENT ? 0 : cgs.scores2);
        }
        OQ_BoardText(ad, title, .21f, .16f, 0xff7961);
        OQ_BoardText(ad, value, .51f, .34f, 0xf7faff);
        OQ_BoardText(ad, footer, .83f, .15f, 0x86d9fa);
    }
}
