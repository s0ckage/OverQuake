// SPDX-License-Identifier: GPL-2.0-or-later
oq/contactGlow
{
    nopicmip
    cull disable
    {
        clampmap gfx/oq/contact.tga
        blendFunc add
        rgbGen vertex
    }
}
oq/plasmaContact
{
    nopicmip
    polygonOffset
    {
        clampmap gfx/oq/contact.tga
        blendFunc add
        rgbGen vertex
    }
}
