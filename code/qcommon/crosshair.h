/*
===========================================================================
Copyright (C) 2026 Quake Zero contributors

This file is part of Quake Zero source code.

Quake Zero source code is free software; you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

Quake Zero source code is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Quake Zero source code; if not, write to the Free Software
Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
===========================================================================
*/
#ifndef __CROSSHAIR_H
#define __CROSSHAIR_H

#include "q_shared.h"

static ID_INLINE float CH_Clamp(float v, float lo, float hi) {
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static ID_INLINE void CH_ParseRGB(const char* text, float* rgb) {
    unsigned int value = 0;
    int digits = 0;

    rgb[0] = rgb[1] = rgb[2] = 1.0f;
    if (!text || !text[0]) {
        return;
    }
    if (text[0] == '0' && (text[1] == 'x' || text[1] == 'X')) {
        text += 2;
    }
    if (*text == '#') ++text;
    while (*text) {
        int digit;

        if (*text >= '0' && *text <= '9') {
            digit = *text - '0';
        } else if (*text >= 'a' && *text <= 'f') {
            digit = *text - 'a' + 10;
        } else if (*text >= 'A' && *text <= 'F') {
            digit = *text - 'A' + 10;
        } else {
            return;
        }
        if (++digits > 8) return;
        value = value * 16 + digit;
        text++;
    }
    if (digits == 6) value = (value << 8) | 255u;
    else if (digits != 8) return;
    rgb[0] = (float)((value >> 24) & 0xff) / 255.0f;
    rgb[1] = (float)((value >> 16) & 0xff) / 255.0f;
    rgb[2] = (float)((value >> 8) & 0xff) / 255.0f;
}

#endif
