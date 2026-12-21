#include <math.h>

/* The menu-only pack has no QZ outline script. Supply the same named
 * thickness ladder to both UI and cgame at shader registration. Draw only
 * the expanded back faces with ordinary depth testing, no through-wall pass. */
static char *OQ_OutlineDefinition(const char *name) {
    static char definition[512];
    int n;
    if (!Q_stricmp(name, "oq/icePreview")) {
        Q_strncpyz(definition,
            "{\n nopicmip\n {\n map textures/effects/icemap.tga\n tcGen environment\n"
            " tcMod rotate 22\n blendFunc add\n rgbGen entity\n }\n}\n",sizeof(definition));
        return definition;
    }
    if (!Q_stricmp(name, "oq/playerTwoTone")) {
        Q_strncpyz(definition,
            "{\n nopicmip\n nomipmaps\n surfaceparm nodlight\n"
            " {\n map *identityLight\n rgbGen entity\n }\n"
            " {\n clampmap gfx/overquake/two_tone_alpha.tga\n tcGen environment\n"
            " blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA\n rgbGen oqEntityDarkTone\n }\n}\n",
            sizeof(definition));
        return definition;
    }
    if (!Q_stricmp(name, "qzBrightWeapon")) {
        Q_strncpyz(definition, "{\n {\n map *identityLight\n rgbGen entity\n }\n}\n", sizeof(definition));
        return definition;
    }
    if (Q_stricmpn(name, "qzOutlineS", 10)) return NULL;
    name += 10;
    if (*name < '0' || *name > '9') return NULL;
    n = *name++ - '0';
    if (*name >= '0' && *name <= '9') n = n * 10 + (*name++ - '0');
    if (*name || n >= 32) return NULL;
    Com_sprintf(definition, sizeof(definition),
        "{\n cull back\n deformVertexes wave 100 sin %.6f 0 0 0\n"
        " {\n map *identityLight\n rgbGen entity\n }\n}\n", 0.25 * pow(1.15, n));
    return definition;
}
