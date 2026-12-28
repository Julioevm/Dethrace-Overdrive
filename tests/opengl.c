#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdio.h>
#include "sdl3_gl.h"
#include "sdl3_gl_hud.h"
#include "sdl3_hud.h"

static void* get_proc(const char* name) {
    return (void*)SDL_GL_GetProcAddress(name);
}

static SDL_Color sample(int x, int y) {
    SDL_Color pixel;
    glReadPixels(x, y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, &pixel);
    return pixel;
}

static void verify_state(void) {
    GLint viewport[4], unit, program;
    glGetIntegerv(GL_VIEWPORT, viewport);
    glGetIntegerv(GL_ACTIVE_TEXTURE, &unit);
    glGetIntegerv(GL_CURRENT_PROGRAM, &program);
    assert(viewport[0] == 8 && viewport[1] == 4 && viewport[2] == 320 && viewport[3] == 240);
    assert(unit == GL_TEXTURE2 && program == 0);
    assert(glIsEnabled(GL_DEPTH_TEST) && glIsEnabled(GL_CULL_FACE) && !glIsEnabled(GL_BLEND));
    assert(glGetError() == GL_NO_ERROR);
}

static void check_depth_passes(void) {
    tSceneLights frame = { 0 };
    frame.projection_x = frame.projection_y = 1.f;
    frame.near_z = .5f;
    frame.far_z = 4.f;
    frame.count = 1;
    tSceneLight* light = &frame.lights[0];
    light->right = light->top = 1.f;
    light->rgb[0] = .5f;
    light->view_to_light.m[0][0] = light->view_to_light.m[1][1] = 4.f;
    light->view_to_light.m[2][2] = 1.f;
    light->view_to_light.m[3][2] = 1.f;
    glClearColor(.25f, .25f, .25f, 1.f);
    glClearDepth(1.);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    GLDrawLights(&frame);
    assert(sample(168, 124).r < 70); // Sky is untouched.
    glClearDepth(4. / 7.); // A plane at view distance 1.
    glClear(GL_DEPTH_BUFFER_BIT);
    GLDrawLights(&frame);
    SDL_Color lit = sample(168, 124);
    assert(lit.r > 180 && lit.g < 70 && sample(40, 124).r < 70);
    verify_state();

    static float heights[192][192];
    tVehicleShadowMap shadow = { 0 };
    shadow.projection_x = shadow.projection_y = 1.f;
    shadow.near_z = .5f;
    shadow.far_z = 4.f;
    shadow.right = shadow.top = 1.f;
    shadow.min_y = .1f;
    shadow.max_y = .5f;
    shadow.drop = 1.f;
    shadow.heights = &heights[0][0];
    shadow.stride = 192;
    shadow.soft = 1;
    shadow.view_to_light.m[3][0] = shadow.view_to_light.m[3][2] = 20.f;
    for (int y = 18; y < 23; ++y) {
        for (int x = 18; x < 23; ++x) {
            heights[y][x] = .2f;
        }
    }
    for (int size = 96; size <= 192; size *= 2) {
        shadow.size = size;
        glClear(GL_COLOR_BUFFER_BIT);
        assert(GLBeginShadows());
        GLDrawShadowMap(&shadow);
        GLEndShadows();
        assert(sample(168, 124).r < 40);
        verify_state();
    }
}

static void check_brightness(void) {
    glClearColor(1.f, .5f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    GLFrameBrightness(640, 480, 100);
    assert(sample(100, 100).r == 255);
    GLFrameBrightness(640, 480, 80);
    SDL_Color pixel = sample(100, 100);
    assert(pixel.r >= 203 && pixel.r <= 205 && pixel.g >= 101 && pixel.g <= 103 && !pixel.b);
    assert(sample(600, 450).r == pixel.r); // Outside the scene viewport.
    verify_state();
    glClearColor(8.f / 255, 16.f / 255, 25.f / 255, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    GLFrameBrightness(640, 480, 100);
    pixel = sample(600, 450);
    assert(pixel.r >= 7 && pixel.r <= 9 && pixel.g >= 15 && pixel.g <= 17 && pixel.b >= 24 && pixel.b <= 26);
    verify_state();
}

static void check_distance_cue(void) {
    tSceneLights frame = { 0 };
    frame.near_z = .5f;
    frame.far_z = 4.f;
    frame.projection_x = frame.projection_y = 1.f;
    frame.cue_range = 4.f;
    frame.cue_strength = 1.f;
    glClearColor(.5f, .5f, .5f, 1.f);
    // A quarter of the depth interval is affected. Near objects and sky
    // must keep their colors, even with no dynamic lights.
    glClearDepth(.5);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    Uint8 original = sample(168, 124).r;
    GLDrawLights(&frame);
    assert(sample(168, 124).r == original);
    glClearDepth(1.);
    glClear(GL_DEPTH_BUFFER_BIT);
    GLDrawLights(&frame);
    assert(sample(168, 124).r == original);

    glClearDepth(.875);
    glClear(GL_DEPTH_BUFFER_BIT);
    GLDrawLights(&frame);
    SDL_Color dark = sample(168, 124);
    assert(dark.r >= 63 && dark.r <= 65);
    frame.cue_grey = 248.f / 255.f;
    glClear(GL_COLOR_BUFFER_BIT);
    GLDrawLights(&frame);
    SDL_Color fog = sample(168, 124);
    assert(fog.r >= 187 && fog.r <= 189 && fog.g == fog.r && fog.b == fog.r);

    // Existing material fog can already exceed the requested attenuation.
    frame.material_density = 4.f;
    glClear(GL_COLOR_BUFFER_BIT);
    GLDrawLights(&frame);
    assert(sample(168, 124).r == original);
    verify_state();
}

static void check_hud(void) {
    static Uint8 pixels[480][640];
    static br_colour palette[256];
    br_pixelmap messages = { 0 };
    messages.pixels = pixels;
    messages.width = messages.row_bytes = 640;
    messages.height = 480;
    for (int i = 0; i < 32; ++i) {
        SDL_memset(&pixels[50 + i][100], 1, 32);
    }
    palette[1] = BR_COLOUR_RGB(12, 34, 250);
    tRaceHud frame = { 0 };
    frame.messages = &messages;
    frame.palette = palette;
    frame.timer_ms = 90000;
    tHudOptions options = { 1, 100, 3 };
    assert(GLHudReady());
    for (int mode = eHudChase; mode <= eHudNativeCockpit; ++mode) {
        frame.view = (tHudView)mode;
        glClear(GL_COLOR_BUFFER_BIT);
        SDL3_HudDrawGL(&frame, &options, 640, 480, 640, 480);
        tHudLayout layout = HudLayout(640, 480, 640, 480, frame.view, &options);
        SDL_Color message = sample((int)(layout.messages.x + layout.messages.w / 2), 480 - (int)layout.messages.y - 12);
        assert(message.b > 240 && message.r < 20);
        verify_state();
    }
}

int main(void) {
    if (!SDL_Init(SDL_INIT_VIDEO)) {
        fprintf(stderr, "No SDL video driver: %s\n", SDL_GetError());
        return 77;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 1);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_Window* window = GLCreateWindow("GL rendering test", 640, 480, SDL_WINDOW_HIDDEN);
    SDL_GLContext context = window ? SDL_GL_CreateContext(window) : NULL;
    if (!context || !gladLoadGLLoader(get_proc) || !GLAD_GL_VERSION_3_1) {
        fprintf(stderr, "No desktop OpenGL 3.1 context: %s\n", SDL_GetError());
        SDL_Quit();
        return 77;
    }
    assert(!glIsEnabled(GL_FRAMEBUFFER_SRGB));
#ifdef _WIN32
    GLint type;
    glGetFramebufferAttachmentParameteriv(GL_FRAMEBUFFER, GL_BACK_LEFT, GL_FRAMEBUFFER_ATTACHMENT_COMPONENT_TYPE, &type);
    assert(type == GL_UNSIGNED_NORMALIZED);
#endif
    glViewport(8, 4, 320, 240);
    glActiveTexture(GL_TEXTURE2);
    glEnable(GL_DEPTH_TEST);
    glEnable(GL_CULL_FACE);
    check_distance_cue();
    check_depth_passes();
    check_brightness();
    check_hud();
    GLHudDestroy();
    GLLightsDestroy();
    SDL_GL_DestroyContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
