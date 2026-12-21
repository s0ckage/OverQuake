// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef TR_TEXT_H
#define TR_TEXT_H

/* The engine parsers only advance the cursor and fill the token buffer.
 * Use a local cursor for the legacy char ** API. A cast of the caller's
 * const char ** would allow writing through an incompatible pointer. */
static ID_INLINE char *R_ParseText(const char **cursor, qboolean allowLineBreaks) {
    char *scan = (char *)*cursor;
    char *token = COM_ParseExt(&scan, allowLineBreaks);
    *cursor = scan;
    return token;
}

static ID_INLINE void R_SkipLine(const char **cursor) {
    char *scan = (char *)*cursor;
    SkipRestOfLine(&scan);
    *cursor = scan;
}

static ID_INLINE qboolean R_SkipSection(const char **cursor, int depth) {
    char *scan = (char *)*cursor;
    qboolean ok = SkipBracedSection(&scan, depth);
    *cursor = scan;
    return ok;
}
#endif
