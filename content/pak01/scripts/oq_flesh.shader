// SPDX-License-Identifier: GPL-2.0-or-later
// Shade each fragment in a single opaque pass, even without the weapon cache.
oq/twoToneFlesh
{
    nomipmaps
    nopicmip
    cull disable
    surfaceparm nodlight
    {
        clampmap *oqFleshRamp
        tcGen environment
        rgbGen entity
    }
}
