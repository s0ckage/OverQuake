models/ova_gore/flesh_fragment
{
 nopicmip
 cull disable
 { map textures/ova_gore/gibs/flesh_red.tga
   rgbGen lightingDiffuse }
}
gfx/ova_gore/blood/flesh_spray
{
 cull disable
 surfaceparm trans
 surfaceparm nonsolid
 { clampmap gfx/ova_gore/blood/flesh_spray.tga
   blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
   rgbGen const ( 0.55 0.08 0.04 )
   alphaGen vertex }
}

// Original textured airborne drops. One existing sprite/stage, source-over;
// no additive glow, extra particles, geometry or animated texture sequence.
gfx/ova_gore/blood/compact_drop
{
 cull disable
 surfaceparm trans
 surfaceparm nonsolid
 { clampmap gfx/ova_gore/blood/compact_drop.tga
   blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
   rgbGen vertex
   alphaGen vertex }
}

oq/stain0
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_01.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain1
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_02.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain2
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_03.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain3
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_04.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain4
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_05.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain5
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_06.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain6
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_07.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}

oq/stain7
{
 nopicmip
 polygonOffset
 cull disable
 { clampmap gfx/ova_gore/user_blood/neutral_08.tga
 blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
 rgbGen vertex
 alphaGen vertex
 }
}
