#include "sdl3_gl.h"
#include <SDL3/SDL.h>
#include <string.h>

SDL_Window* GLCreateWindow(const char* title, int width, int height, SDL_WindowFlags flags) {
    flags |= SDL_WINDOW_OPENGL;
#ifdef _WIN32
    // Unconstrained WGL selection can return an FP16 back buffer. At desktop
    // size Windows may present its already encoded palette values as linear.
    // Request an SDR-compatible format, leaving GL_FRAMEBUFFER_SRGB disabled.
    SDL_GL_SetAttribute(SDL_GL_FRAMEBUFFER_SRGB_CAPABLE, 1);
    SDL_Window* window = SDL_CreateWindow(title, width, height, flags);
    if (window) {
        return window;
    }
    SDL_Log("sRGB-capable window unavailable, retrying with default format: %s", SDL_GetError());
    SDL_GL_SetAttribute(SDL_GL_FRAMEBUFFER_SRGB_CAPABLE, -1);
#endif
    return SDL_CreateWindow(title, width, height, flags);
}

int GLAttachShader(GLuint program, GLenum stage, const char* version, const char* body) {
    const char* source[] = { version, body };
    GLuint shader = glCreateShader(stage);
    GLint ok;
    glShaderSource(shader, 2, source, NULL);
    glCompileShader(shader);
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (ok) {
        glAttachShader(program, shader);
    } else {
        char log[512] = { 0 };
        glGetShaderInfoLog(shader, sizeof(log), NULL, log);
        SDL_Log("GL shader compilation failed: %s", log);
    }
    glDeleteShader(shader);
    return ok != 0;
}

// Both passes run inside BRender's context. Preserve the state used by its
// cached material bindings, following transparent draws and mirror passes.
void GLSaveState(tGLState* state) {
    state->blend = glIsEnabled(GL_BLEND);
    state->depth = glIsEnabled(GL_DEPTH_TEST);
    state->cull = glIsEnabled(GL_CULL_FACE);
    glGetIntegerv(GL_VIEWPORT, state->viewport);
    glGetIntegerv(GL_CURRENT_PROGRAM, &state->program);
    glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &state->vao);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &state->vbo);
    glGetIntegerv(GL_ACTIVE_TEXTURE, &state->active);
    glGetIntegerv(GL_BLEND_SRC_RGB, &state->src);
    glGetIntegerv(GL_BLEND_DST_RGB, &state->dst);
    glGetIntegerv(GL_BLEND_SRC_ALPHA, &state->src_alpha);
    glGetIntegerv(GL_BLEND_DST_ALPHA, &state->dst_alpha);
    glActiveTexture(GL_TEXTURE0);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &state->texture);
}

void GLRestoreState(const tGLState* state) {
    glBindVertexArray(state->vao);
    glBindBuffer(GL_ARRAY_BUFFER, state->vbo);
    glUseProgram(state->program);
    glBindTexture(GL_TEXTURE_2D, state->texture);
    glActiveTexture(state->active);
    glBlendFuncSeparate(state->src, state->dst, state->src_alpha, state->dst_alpha);
    if (state->blend) glEnable(GL_BLEND);
    else glDisable(GL_BLEND);
    if (state->depth) glEnable(GL_DEPTH_TEST);
    if (state->cull) glEnable(GL_CULL_FACE);
    glViewport(state->viewport[0], state->viewport[1], state->viewport[2], state->viewport[3]);
}

static struct {
    GLuint program, vao, depth, shadow;
    GLint shadow_params, shadow_sampler, previous_shadow;
    int shadow_size;
    tGLState state;
    GLint bounds, projection, transform, colour, cue;
    int width, height;
    bool unavailable;
} lighting;

void GLLightsDestroy(void) {
    if (lighting.program) {
        glDeleteTextures(1, &lighting.depth);
        glDeleteTextures(1, &lighting.shadow);
        glDeleteVertexArrays(1, &lighting.vao);
        glDeleteProgram(lighting.program);
    }
    memset(&lighting, 0, sizeof(lighting));
}

static bool init_lights(void) {
    GLint bits = 0, samples = 0, linked = 0;
    // Copying default framebuffer depth into a texture requires desktop GL
    // and a single-sample depth buffer. Otherwise keep classic lighting.
    if (!glCopyTexSubImage2D || strstr((const char*)glGetString(GL_VERSION), "OpenGL ES")) {
        return false;
    }
    glGetFramebufferAttachmentParameteriv(GL_FRAMEBUFFER, GL_DEPTH, GL_FRAMEBUFFER_ATTACHMENT_DEPTH_SIZE, &bits);
    glGetIntegerv(GL_SAMPLES, &samples);
    if (!bits || samples > 1) {
        return false;
    }
    GLuint program = glCreateProgram();
    if (!program) {
        return false;
    }
    if (GLAttachShader(program, GL_VERTEX_SHADER, "#version 140\n",
        "uniform vec4 bounds; out vec2 uv;"
        "void main(){"
        " vec2 corner=vec2(gl_VertexID & 1,gl_VertexID >> 1);"
        " uv=mix(bounds.xy,bounds.zw,corner);"
        " gl_Position=vec4(uv*2.0-1.0,0.0,1.0);"
        "}")
        && GLAttachShader(program, GL_FRAGMENT_SHADER, "#version 140\n",
        "uniform sampler2D sceneDepth; uniform vec4 projection;"
        "uniform mat4x3 viewToLight; uniform vec3 colour;"
        "uniform sampler2D heights; uniform vec4 shadow; uniform vec4 cue;"
        "in vec2 uv; out vec4 result;"
        "float coverage(vec2 p,float y){"
        " ivec2 i=ivec2(p); vec2 f=fract(p);"
        " vec4 h=vec4(texelFetch(heights,i,0).r,texelFetch(heights,i+ivec2(1,0),0).r,"
        " texelFetch(heights,i+ivec2(0,1),0).r,texelFetch(heights,i+ivec2(1,1),0).r);"
        " vec4 c=vec4(greaterThan(h,vec4(y)));"
        " return mix(mix(c.x,c.y,f.x),mix(c.z,c.w,f.x),f.y);"
        "}"
        "void main(){"
        " float depth=texture(sceneDepth,uv).r;"
        " if(depth>=1.0) discard;"
        " float n=projection.z, f=projection.w;"
        " float distance=n*f/(f-depth*(f-n));"
        " if(cue.y>0.0){"
        "   float amount=(1.0-(1.0-depth)*cue.x)*cue.y;"
        "   if(amount<=0.0) discard;"
        // Combine with the existing exponential fog without applying it twice.
        "   float d=distance/f;"
        "   float a=1.0-(1.0-amount)*exp(cue.w*d*d);"
        "   result=vec4(vec3(cue.z),clamp(a,0.0,1.0)); return;"
        " }"
        " vec3 view=vec3((uv*2.0-1.0)/projection.xy,-1.0)*distance;"
        " vec3 local=viewToLight*vec4(view,1.0);"
        " if(shadow.z>0.0){"
        "   float size=float(textureSize(heights,0).x); vec2 p=local.xz; float y=local.y;"
        "   if(min(p.x,p.y)<1.0 || max(p.x,p.y)>=size-2.0 || y>shadow.y || y<=shadow.x-shadow.z) discard;"
        "   float a;"
        "   if(shadow.w==0.0) a=texelFetch(heights,ivec2(p+0.5),0).r>y ? 1.0 : 0.0;"
        "   else {"
        "     if(size>96.0) a=0.25*(coverage(p-vec2(.8,.5),y)+coverage(p+vec2(.8,.5),y)"
        "       +coverage(p+vec2(-.5,.8),y)+coverage(p+vec2(.5,-.8),y));"
        "     else a=coverage(p,y);"
        "     a*=0.52*clamp(1.0-(shadow.x-y)/shadow.z,0.0,1.0);"
        "   }"
        "   result=vec4(0,0,0,a); return;"
        " }"
        " float intensity=max(0.0,1.0-dot(local,local));"
        " result=vec4(colour*intensity*intensity,0.0);"
        "}")) {
        glLinkProgram(program);
        glGetProgramiv(program, GL_LINK_STATUS, &linked);
    }
    if (!linked) {
        glDeleteProgram(program);
        return false;
    }
    lighting.program = program;
    lighting.bounds = glGetUniformLocation(program, "bounds");
    lighting.projection = glGetUniformLocation(program, "projection");
    lighting.transform = glGetUniformLocation(program, "viewToLight");
    lighting.colour = glGetUniformLocation(program, "colour");
    lighting.cue = glGetUniformLocation(program, "cue");
    lighting.shadow_params = glGetUniformLocation(program, "shadow");
    lighting.shadow_sampler = glGetUniformLocation(program, "heights");
    glGenTextures(1, &lighting.shadow);
    glGenTextures(1, &lighting.depth);
    glGenVertexArrays(1, &lighting.vao);
    return true;
}

int GLDepthReady(void) {
    if (!lighting.unavailable && !lighting.program && !init_lights()) {
        lighting.unavailable = true;
        SDL_Log("Scene depth unavailable. Using classic lighting and shadows.");
    }
    return !lighting.unavailable;
}

static int begin_depth_pass(void) {
    if (!GLDepthReady()) {
        return 0;
    }
    GLSaveState(&lighting.state);
    int w = lighting.state.viewport[2], h = lighting.state.viewport[3];
    if (w <= 0 || h <= 0) {
        GLRestoreState(&lighting.state);
        return 0;
    }
    glBindTexture(GL_TEXTURE_2D, lighting.depth);
    if (lighting.width != w || lighting.height != h) {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH_COMPONENT24, w, h, 0, GL_DEPTH_COMPONENT, GL_UNSIGNED_INT, NULL);
        lighting.width = w;
        lighting.height = h;
    }
    glCopyTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, lighting.state.viewport[0], lighting.state.viewport[1], w, h);
    if (glGetError() != GL_NO_ERROR) {
        GLRestoreState(&lighting.state);
        lighting.unavailable = true;
        SDL_Log("Scene depth copy failed. Using classic lighting and shadows.");
        return 0;
    }
    glDisable(GL_CULL_FACE);
    glDisable(GL_DEPTH_TEST);
    glEnable(GL_BLEND);
    glUseProgram(lighting.program);
    glBindVertexArray(lighting.vao);
    return 1;
}

int GLBeginShadows(void) {
    if (!begin_depth_pass()) {
        return 0;
    }
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glActiveTexture(GL_TEXTURE1);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &lighting.previous_shadow);
    glBindTexture(GL_TEXTURE_2D, lighting.shadow);
    glUniform1i(lighting.shadow_sampler, 1);
    return 1;
}

void GLDrawShadowMap(const tVehicleShadowMap* map) {
    GLint row_length;
    glGetIntegerv(GL_UNPACK_ROW_LENGTH, &row_length);
    glPixelStorei(GL_UNPACK_ROW_LENGTH, map->stride);
    if (lighting.shadow_size != map->size) {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_R32F, map->size, map->size, 0, GL_RED, GL_FLOAT, map->heights);
        lighting.shadow_size = map->size;
    } else {
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, map->size, map->size, GL_RED, GL_FLOAT, map->heights);
    }
    glPixelStorei(GL_UNPACK_ROW_LENGTH, row_length);
    glUniform4f(lighting.projection, map->projection_x, map->projection_y, map->near_z, map->far_z);
    glUniform4f(lighting.bounds, map->left, map->bottom, map->right, map->top);
    glUniform4f(lighting.shadow_params, map->min_y, map->max_y, map->drop, (float)map->soft);
    glUniformMatrix4x3fv(lighting.transform, 1, GL_FALSE, &map->view_to_light.m[0][0]);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

void GLEndShadows(void) {
    glBindTexture(GL_TEXTURE_2D, lighting.previous_shadow);
    glActiveTexture(GL_TEXTURE0);
    GLRestoreState(&lighting.state);
}

void GLDrawLights(const tSceneLights* frame) {
    if (!begin_depth_pass()) {
        return;
    }
    glBlendFunc(GL_ONE, GL_ONE);
    glUniform4f(lighting.shadow_params, 0, 0, 0, 0);
    glUniform4f(lighting.projection, frame->projection_x, frame->projection_y, frame->near_z, frame->far_z);
    for (int i = 0; i < frame->count; ++i) {
        const tSceneLight* light = &frame->lights[i];
        glUniform4f(lighting.bounds, light->left, light->bottom, light->right, light->top);
        glUniformMatrix4x3fv(lighting.transform, 1, GL_FALSE, &light->view_to_light.m[0][0]);
        glUniform3fv(lighting.colour, 1, light->rgb);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    }
    if (frame->cue_strength > 0.f) {
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glUniform4f(lighting.bounds, 0, 0, 1, 1);
        glUniform4f(lighting.cue, frame->cue_range, frame->cue_strength, frame->cue_grey, frame->material_density);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        glUniform4f(lighting.cue, 0, 0, 0, 0);
    }
    GLRestoreState(&lighting.state);
}
