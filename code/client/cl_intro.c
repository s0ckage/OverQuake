/*
===========================================================================
Copyright (C) 1999-2005 Id Software, Inc.

This file is part of Quake III Arena source code.

Quake III Arena source code is free software; you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

Quake III Arena source code is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Quake III Arena source code; if not, write to the Free Software
Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
===========================================================================
*/

#include "client.h"


#include <limits.h>
#include <SDL3/SDL.h>
#define STBI_ONLY_JPEG
#define STBI_NO_STDIO
#define STBI_NO_LINEAR
#define STBI_NO_HDR
#define STBI_MAX_DIMENSIONS 1536
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#include "../SDL3/src/video/stb_image.h"

#define INTRO_BG0 ((intro.gore?5.98f:4.52f)+intro.delay)
#define INTRO_END (INTRO_BG0 + .18f)
#define INTRO_WARM_MS 220
#define STRIKE_RATE 44100
#define STRIKE_SAMPLES (STRIKE_RATE * 9 / 2)
#define STRIKE_LEAD (STRIKE_RATE*20/10)
#define STRIKE_CAP (STRIKE_SAMPLES+STRIKE_LEAD+STRIKE_RATE*2)
#define STRIKE_LIMIT (512 * 1024)

static struct {
    enum {INTRO_IDLE, INTRO_RUNNING, INTRO_DONE} state;
    float time;
    int last, warm, swallowKey, frame, played;
    int warmWidth, warmHeight;
    unsigned warmStart;
    float delay;
    qboolean gore;
    char held[MAX_STRING_CHARS];
    fileHandle_t file;
    byte *audio, *jpg, *pixels;
} intro = {INTRO_IDLE,0,0,0,-1};

#include "oq_runon.inc"

static void Intro_End(void) {
    intro.state = INTRO_DONE;
    if (intro.file) FS_FCloseFile(intro.file);
    if (intro.audio) Z_Free(intro.audio);
    if (intro.pixels) stbi_image_free(intro.pixels);
    intro.file = 0;
    intro.audio = intro.jpg = intro.pixels = NULL;
}

// OQS2: stereo signed PCM16LE, then a stream of length-prefixed JPEGs.
// Keep only one decoded frame. A slow GPU can skip frames without decoding them.
static qboolean Intro_Register(void) {
    byte id[4];
    if (!re.DrawStretchRaw || FS_FOpenFileRead("video/strike.oqv",&intro.file,qtrue) < 4 + STRIKE_SAMPLES*4 ||
        FS_Read(id,4,intro.file)!=4 || memcmp(id,"OQS2",4)) {
        Intro_End();
        return qfalse;
    }
    intro.frame = 65; // The run-in has no pre-rendered frames.
    intro.audio = Z_Malloc(STRIKE_CAP*4 + STRIKE_LIMIT);
    intro.jpg = intro.audio + STRIKE_CAP*4;
    if (FS_Read(intro.audio,STRIKE_SAMPLES*4,intro.file) != STRIKE_SAMPLES*4) {
        Intro_End();
        return qfalse;
    }
    // Leave time for the run-in before the actor starts the gesture.
    memmove(intro.audio+STRIKE_LEAD*4,intro.audio,STRIKE_SAMPLES*4);
    memset(intro.audio,0,STRIKE_LEAD*4);
    intro.delay=STRIKE_LEAD/(float)STRIKE_RATE;
    Intro_LoadRunner();
    // Gameplay profiles can disable particles without changing the title.
    intro.gore = com_blood->integer && Cvar_Get("cl_introGibs","1",CVAR_ARCHIVE)->integer;
    if(intro.gore){
        Intro_Sound("sound/ova_gore/explode_01.wav",1.96f,.33f,qfalse);
        Intro_Sound("sound/ova_gore/heavy_02.wav",2.56f,.28f,qfalse);
        Intro_Sound("sound/ova_gore/detach_01.wav",3.53f,.23f,qfalse);
        Intro_Sound("sound/ova_gore/drip_01.wav",4.1f,.28f,qfalse);
    }
    return qtrue;
}

static void Intro_Render(float t) {
    int w=cls.glconfig.vidWidth, h=cls.glconfig.vidHeight;
    int width=MIN(w*4/3,h*16/9), height=width*9/16;
    // Anchor the first lightning frame to the same clock as the voice.
    float movie=t-intro.delay;
    int target=MIN(intro.gore?182:119,(int)(36*movie));
    int samples=MIN(STRIKE_CAP,(int)((t+.090f)*STRIKE_RATE));
    qboolean dirty=intro.frame != target;
    vec4_t black={0,0,0,1};
    while (intro.frame < target) {
        int length,x,y,c;
        if(intro.frame==68 && intro.gore){
            fileHandle_t hit=0;
            if(FS_FOpenFileRead("video/impact.oqv",&hit,qtrue)>4){
                FS_FCloseFile(intro.file);
                intro.file=hit;
            }else{if(hit)FS_FCloseFile(hit);intro.gore=qfalse;}
        }
        if (FS_Read(&length,4,intro.file)!=4 || (length=LittleLong(length))<=0 ||
            length>STRIKE_LIMIT || FS_Read(intro.jpg,length,intro.file)!=length) {
            Intro_End();
            return;
        }
        if (++intro.frame != target) continue;
        stbi_image_free(intro.pixels);
        intro.pixels=stbi_load_from_memory(intro.jpg,length,&x,&y,&c,4);
        if (!intro.pixels || x!=1536 || y!=864) {
            Intro_End();
            return;
        }
    }
    if (samples>intro.played) {
        S_RawSamples(0,samples-intro.played,STRIKE_RATE,2,2,intro.audio+4*intro.played,1,-1);
        intro.played=samples;
    }
    re.SetColor(black);
    re.DrawStretchPic(0,0,w,h,0,0,0,0,cls.whiteShader);
    re.SetColor(NULL);
    if(intro.pixels)re.DrawStretchRaw((w-width)/2,(h-height)/2,width,height,1536,864,intro.pixels,14,dirty);
    Intro_Runner(movie,t,height);
    if (t<.09f || t>INTRO_BG0-.32f) {
        black[3]=Com_Clamp(0,1,MAX(1-t/.09f,(t-INTRO_BG0+.32f)/.32f));
        re.SetColor(black);
        re.DrawStretchPic(0,0,w,h,0,0,0,0,cls.whiteShader);
        re.SetColor(NULL);
    }
}


static void Intro_Start(void) {
    if (intro.state != INTRO_IDLE) {
        return;
    }
    if (com_dedicated->integer || clc.state != CA_DISCONNECTED || !Intro_Register()) {
        Intro_End();
        return;
    }
    // The base mixer has one raw stream, shared with cinematics and music.
    S_StopBackgroundTrack();
    intro.state = INTRO_RUNNING;
    intro.time = 0.0f;
    intro.last = cls.realtime;
    intro.warmStart = Sys_Milliseconds();
    intro.warm = INTRO_WARM_MS;
}

static void Intro_Release(void) {
    char command[MAX_STRING_CHARS + 1];

    if (!intro.held[0]) {
        return;
    }
    Com_sprintf(command, sizeof(command), "%s\n", intro.held);
    intro.held[0] = '\0';
    Cbuf_ExecuteText(EXEC_INSERT, command);
}

qboolean CL_IntroHold(const char* command) {
    if (!cls.rendererStarted) {
        return qfalse;
    }
    if (intro.state == INTRO_IDLE) {
        Intro_End();
    }
    if (intro.state != INTRO_RUNNING) {
        return qfalse;
    }
    Q_strncpyz(intro.held, command, sizeof(intro.held));
    return qtrue;
}

qboolean CL_IntroActive(void) {
    return intro.state == INTRO_RUNNING;
}

qboolean CL_IntroCoversUI(void) {
    Intro_Start();
    return intro.state == INTRO_RUNNING && clc.state == CA_DISCONNECTED && intro.time < INTRO_BG0;
}

void CL_IntroDraw(void) {
    int now, dt;

    Intro_Start();
    if (intro.state != INTRO_RUNNING) {
        Intro_Release();
        return;
    }
    if ((clc.state != CA_DISCONNECTED && intro.time < INTRO_BG0) || !re.DrawStretchRaw) {
        Intro_End();
        return;
    }
    now = cls.realtime;
    dt = now - intro.last;
    intro.last = now;
    // Do not advance video or audio during the launcher handoff, before
    // the game window can present frames. Discard the last startup delta.
    if (intro.warm) {
        unsigned elapsed = (unsigned)Sys_Milliseconds() - intro.warmStart;
        SDL_Window *active = SDL_GetKeyboardFocus();
        // The launcher can retain keyboard focus even though the game is
        // already visible. Never raise a window or alter audio/input focus.
        if (!active && !intro.held[0] && elapsed >= 750u) {
            int count = 0, i;
            SDL_Window **windows = SDL_GetWindows(&count);
            for (i = 0; windows && i < count; ++i) {
                int w, h;
                if (!(SDL_GetWindowFlags(windows[i]) & (SDL_WINDOW_HIDDEN | SDL_WINDOW_MINIMIZED)) &&
                    SDL_GetWindowSizeInPixels(windows[i], &w, &h) &&
                    w == cls.glconfig.vidWidth && h == cls.glconfig.vidHeight) {
                    active = windows[i];
                    break;
                }
            }
            SDL_free(windows);
        }
        // Windows may keep focus on the launcher. Never leave the menu
        // covered indefinitely or block a pending connect in that case.
        if (elapsed >= (intro.held[0] ? 1500u : 6000u)) {
            Com_DPrintf("Intro: window handoff timed out, revealing menu\n");
            Intro_End();
            Intro_Release();
            return;
        }
        if (!active || (SDL_GetWindowFlags(active) & (SDL_WINDOW_HIDDEN | SDL_WINDOW_MINIMIZED)) ||
            cls.glconfig.vidWidth < 32 || cls.glconfig.vidHeight < 32) {
            intro.warm = INTRO_WARM_MS;
            return;
        }
        // Fast clients can present ten frames before the desktop even
        // finishes showing the window. Start after stable visible time.
        if (intro.warmWidth != cls.glconfig.vidWidth || intro.warmHeight != cls.glconfig.vidHeight) {
            intro.warmWidth = cls.glconfig.vidWidth;
            intro.warmHeight = cls.glconfig.vidHeight;
            intro.warm = INTRO_WARM_MS;
            return;
        }
        intro.warm -= MIN(MAX(dt,0),50);
        if (intro.warm > 0) return;
        intro.warm = 0;
        dt = 0;
    }
    if (dt < 0) {
        dt = 0;
    } else if (dt > 50) {
        dt = 50;
    }
    intro.time += dt * 0.001f;
    if (intro.time >= INTRO_END) {
        Intro_End();
        return;
    }
    if (intro.time >= INTRO_BG0) {
        vec4_t bg={0,0,0,(INTRO_END-intro.time)/.18f};
        Intro_Release();
        re.SetColor(bg);
        re.DrawStretchPic(0,0,cls.glconfig.vidWidth,cls.glconfig.vidHeight,0,0,0,0,cls.whiteShader);
        re.SetColor(NULL);
        return;
    }
    Intro_Render(intro.time);
}

qboolean CL_IntroKey(int key, qboolean down) {
    if (intro.state == INTRO_RUNNING) {
        // Ignore launcher activation still queued before the first visible frame.
        if (down && (!intro.warm || key == K_ESCAPE)) {
            intro.swallowKey = key;
            // Consume the press and its release, including clicks during the fade.
            Intro_End();
        }
        return qtrue;
    }
    if (intro.swallowKey >= 0 && key == intro.swallowKey) {
        if (!down) {
            intro.swallowKey = -1;
        }
        return qtrue;
    }
    return qfalse;
}

qboolean CL_IntroChar(void) {
    return intro.state == INTRO_RUNNING || intro.swallowKey >= 0;
}

void CL_IntroShutdown(void) {
    if (intro.state == INTRO_RUNNING) {
        Intro_End();
    }

}
