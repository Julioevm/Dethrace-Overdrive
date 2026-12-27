#ifndef SDL3_GL_H
#define SDL3_GL_H

#include <glad/glad.h>
#include <SDL3/SDL_video.h>
#include "harness/lights.h"

typedef struct {
    GLint program, vao, vbo, active, texture, viewport[4], src, dst, src_alpha, dst_alpha;
    GLboolean blend, depth, cull;
} tGLState;

SDL_Window* GLCreateWindow(const char* title, int width, int height, SDL_WindowFlags flags);
void GLSaveState(tGLState* state);
void GLRestoreState(const tGLState* state);
int GLAttachShader(GLuint program, GLenum stage, const char* version, const char* body);
int GLDepthReady(void);
int GLBeginShadows(void);
void GLDrawShadowMap(const tVehicleShadowMap* map);
void GLEndShadows(void);
void GLDrawLights(const tSceneLights* frame);
void GLLightsDestroy(void);

#endif
