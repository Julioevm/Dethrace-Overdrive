#ifndef SDL3_GL_HUD_H
#define SDL3_GL_HUD_H

#include <SDL3/SDL.h>
#include "harness/hooks.h"

int GLHudReady(void);
void GLFrameBrightness(int width, int height, int percent);
void GLHudDestroy(void);
void GLHudQuad(SDL_FPoint a, SDL_FPoint b, SDL_FPoint c, SDL_FPoint d, SDL_Color colour);
void GLHudMessage(SDL_FRect rect);
void GLHudSubmit(int width, int height, const br_pixelmap* messages, SDL_Rect bounds, const br_colour* palette);

#endif
