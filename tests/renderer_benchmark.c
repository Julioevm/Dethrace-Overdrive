// Built only with DETHRACE_RENDER_BENCHMARK. Run on a disposable game copy.
#include "renderer_benchmark.h"
#include "car.h"
#include "cutscene.h"
#include "globvars.h"
#include "globvrkm.h"
#include "globvrpb.h"
#include "graphics.h"
#include "harness/config.h"
#include "init.h"
#include "loading.h"
#include "mainloop.h"
#include "newgame.h"
#include "opponent.h"
#include "piping.h"
#include "racestrt.h"
#include "replay.h"
#include "sound.h"
#include "structur.h"
#include "utility.h"
#include "world.h"

#include <SDL3/SDL.h>
#include <glad/glad.h>
#include <stdio.h>
#include <stdlib.h>

// Use a fixed simulation step. SDL's performance counter remains real time.
enum { FIRST_FRAME = 121, REWIND = 350, RESUME = 430, LAST_FRAME = 445 };
enum { TIME_ELAPSED = 0x88bf };
unsigned int gBenchmarkClock;
extern void (*gBenchmarkPresent)(SDL_Renderer*, SDL_Window*, int, int, int);

static int frame;
static GLuint queries[LAST_FRAME + 1];
static Uint64 ticks[LAST_FRAME + 1][3];
static bool gpu_time;
static FILE* poses;
static struct {
    size_t texture_bytes, buffer_bytes, copied_pixels;
    int draws;
} transfers[LAST_FRAME + 1];

static void fail(const char* reason) {
    fprintf(stderr, "Benchmark failed at frame %d: %s\n", frame, reason);
    exit(EXIT_FAILURE);
}

// Count API payloads, excluding storage allocation, driver padding and DMA
// details. GLAD is shared by the renderer and the game in this test process.
static PFNGLTEXIMAGE2DPROC texture_image;
static PFNGLTEXSUBIMAGE2DPROC texture_update;
static PFNGLCOPYTEXSUBIMAGE2DPROC texture_copy;
static PFNGLBUFFERDATAPROC buffer_data;
static PFNGLBUFFERSUBDATAPROC buffer_update;
static PFNGLDRAWARRAYSPROC draw_arrays;
static PFNGLDRAWELEMENTSPROC draw_elements;

static int pixel_size(GLenum format, GLenum type) {
    switch (type) {
    case GL_UNSIGNED_BYTE:
        if (format == GL_RGB || format == GL_BGR) return 3;
        if (format == GL_RGBA || format == GL_BGRA) return 4;
        return 1;
    case GL_UNSIGNED_BYTE_3_3_2:
        return 1;
    case GL_UNSIGNED_SHORT:
    case GL_UNSIGNED_SHORT_1_5_5_5_REV:
    case GL_UNSIGNED_SHORT_5_5_5_1:
    case GL_UNSIGNED_SHORT_5_6_5:
    case GL_UNSIGNED_SHORT_4_4_4_4:
    case GL_UNSIGNED_SHORT_4_4_4_4_REV:
        return 2;
    case GL_UNSIGNED_INT_8_8_8_8_REV:
        return 4;
    case GL_FLOAT:
        if (format == GL_RED) return 4;
    }
    fail("unrecognized GL texture format");
    return 0;
}

static void APIENTRY count_image(GLenum target, GLint level, GLint internal, GLsizei w, GLsizei h,
    GLint border, GLenum format, GLenum type, const void* data) {
    if (data) transfers[frame].texture_bytes += (size_t)w * h * pixel_size(format, type);
    texture_image(target, level, internal, w, h, border, format, type, data);
}

static void APIENTRY count_update(GLenum target, GLint level, GLint x, GLint y, GLsizei w, GLsizei h,
    GLenum format, GLenum type, const void* data) {
    transfers[frame].texture_bytes += (size_t)w * h * pixel_size(format, type);
    texture_update(target, level, x, y, w, h, format, type, data);
}

static void APIENTRY count_copy(GLenum target, GLint level, GLint dx, GLint dy, GLint x, GLint y, GLsizei w, GLsizei h) {
    transfers[frame].copied_pixels += (size_t)w * h;
    texture_copy(target, level, dx, dy, x, y, w, h);
}

static void APIENTRY count_buffer(GLenum target, GLsizeiptr size, const void* data, GLenum usage) {
    if (data) transfers[frame].buffer_bytes += size;
    buffer_data(target, size, data, usage);
}

static void APIENTRY count_buffer_update(GLenum target, GLintptr offset, GLsizeiptr size, const void* data) {
    transfers[frame].buffer_bytes += size;
    buffer_update(target, offset, size, data);
}

static void APIENTRY count_arrays(GLenum mode, GLint first, GLsizei count) {
    transfers[frame].draws++;
    draw_arrays(mode, first, count);
}

static void APIENTRY count_elements(GLenum mode, GLsizei count, GLenum type, const void* indices) {
    transfers[frame].draws++;
    draw_elements(mode, count, type, indices);
}

static void start_counters(void) {
    texture_image = glTexImage2D;
    texture_update = glTexSubImage2D;
    texture_copy = glCopyTexSubImage2D;
    buffer_data = glBufferData;
    buffer_update = glBufferSubData;
    draw_arrays = glDrawArrays;
    draw_elements = glDrawElements;
    glTexImage2D = count_image;
    glTexSubImage2D = count_update;
    if (texture_copy) glCopyTexSubImage2D = count_copy;
    glBufferData = count_buffer;
    glBufferSubData = count_buffer_update;
    glDrawArrays = count_arrays;
    glDrawElements = count_elements;
}

static bool capture(int i) {
    return i % 50 == 0 || i == REWIND + 5 || i == RESUME + 5;
}

// Both renderers call this after the HUD and immediately before presentation.
static void before_present(SDL_Renderer* renderer, SDL_Window* window, int width, int height, int hud_pixels) {
    if (ticks[frame][1]) {
        fail("more than one presentation per frame");
    }
    if (gpu_time) {
        glEndQuery(TIME_ELAPSED);
    }
    ticks[frame][1] = SDL_GetPerformanceCounter();
    if (renderer) {
        if (width != harness_game_config.display.width || height != harness_game_config.display.height) {
            fail("software renderer fell back to classic resolution");
        }
        transfers[frame].texture_bytes = ((size_t)width * height + hud_pixels) * sizeof(Uint32);
    }
    if (!capture(frame)) {
        return;
    }
    int w, h;
    if (!SDL_GetWindowSizeInPixels(window, &w, &h)) {
        fail(SDL_GetError());
    }
    SDL_Surface* image;
    if (renderer) {
        // SDL reads only the current viewport. Include the letterbox bars
        // when replay switches back to a classic logical resolution.
        int logical_w, logical_h;
        SDL_RendererLogicalPresentation mode;
        if (!SDL_GetRenderLogicalPresentation(renderer, &logical_w, &logical_h, &mode)
            || !SDL_SetRenderLogicalPresentation(renderer, 0, 0, SDL_LOGICAL_PRESENTATION_DISABLED)) {
            fail(SDL_GetError());
        }
        image = SDL_RenderReadPixels(renderer, NULL);
        if (!SDL_SetRenderLogicalPresentation(renderer, logical_w, logical_h, mode)) {
            fail(SDL_GetError());
        }
    } else {
        image = SDL_CreateSurface(w, h, SDL_PIXELFORMAT_RGBA32);
        if (image) {
            glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, image->pixels);
            if (!SDL_FlipSurface(image, SDL_FLIP_VERTICAL)) {
                fail(SDL_GetError());
            }
        }
    }
    if (!image || image->w != w || image->h != h) {
        fail("unable to capture the whole drawable");
    }
    char name[64];
    snprintf(name, sizeof(name), "frame-%d.bmp", frame);
    if (!SDL_SaveBMP(image, name)) {
        fail(SDL_GetError());
    }
    SDL_DestroySurface(image);
}

static void record_pose(const br_matrix34* pose) {
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 3; ++j) {
            fprintf(poses, ",%.9g", pose->m[i][j]);
        }
    }
}

static void finish(void) {
    if (gpu_time) {
        glFinish();
    }
    if (fclose(poses)) {
        fail("writing poses.csv");
    }
    FILE* out = fopen("frames.csv", "w");
    if (!out) {
        fail("opening frames.csv");
    }
    double ms = 1000. / SDL_GetPerformanceFrequency();
    fprintf(out, "frame,phase,capture,submit_ms,render_ms,gpu_ms,texture_bytes,buffer_bytes,copied_pixels,gl_draws\n");
    for (int i = FIRST_FRAME; i <= LAST_FRAME; ++i) {
        const char* phase = i <= REWIND ? "race" : i <= RESUME ? "rewind" : "resume";
        fprintf(out, "%d,%s,%d,%.5f,%.5f,", i, phase,
            capture(i),
            ms * (ticks[i][1] - ticks[i][0]), ms * (ticks[i][2] - ticks[i][0]));
        if (gpu_time) {
            GLuint ns;
            glGetQueryObjectuiv(queries[i], GL_QUERY_RESULT, &ns);
            fprintf(out, "%.5f", ns * 1.e-6);
        }
        fprintf(out, ",%zu,%zu,%zu,%d\n", transfers[i].texture_bytes, transfers[i].buffer_bytes,
            transfers[i].copied_pixels, transfers[i].draws);
    }
    if (fclose(out)) {
        fail("writing frames.csv");
    }
    if (harness_game_config.renderer == eRendererOpenGL && glGetError() != GL_NO_ERROR) {
        fail("OpenGL error");
    }
    exit(EXIT_SUCCESS);
}

void BenchmarkStep(void) {
    ++frame;
    if (frame > LAST_FRAME) {
        fail("missed last draw");
    }
    if (!gAction_replay_mode) {
        gBenchmarkClock += 40;
    }
    srand(77 + frame);
}

void BenchmarkRender(void) {
    if (frame < FIRST_FRAME) {
        // Keep the countdown cheap on software while initializing replay.
        if (frame % 10 == 0) {
            RenderAFrame(1);
        }
        return;
    }
    if (frame == FIRST_FRAME) {
        if (!!gProgram_state.cockpit_on != (SDL_getenv("DETHRACE_BENCHMARK_COCKPIT") != NULL)) {
            fail("unexpected camera view");
        }
        if (harness_game_config.renderer == eRendererOpenGL) {
            start_counters();
        }
        gpu_time = harness_game_config.renderer == eRendererOpenGL
            && SDL_GL_ExtensionSupported("GL_ARB_timer_query");
        if (gpu_time) {
            glGenQueries(LAST_FRAME + 1, queries);
        }
    }
    fprintf(poses, "%d,%d,%u", frame, gAction_replay_mode, GetRaceTime());
    record_pose(&gCamera_to_world);
    for (int i = 0; i < gCurrent_race.number_of_racers; ++i) {
        fprintf(poses, ",%d", gCurrent_race.opponent_list[i].index);
        record_pose(&gCurrent_race.opponent_list[i].car_spec->car_master_actor->t.t.mat);
    }
    fputc('\n', poses);
    gBenchmarkPresent = before_present;
    ticks[frame][0] = SDL_GetPerformanceCounter();
    if (gpu_time) {
        glBeginQuery(TIME_ELAPSED, queries[frame]);
    }
    RenderAFrame(1);
    ticks[frame][2] = SDL_GetPerformanceCounter();
    gBenchmarkPresent = NULL;
    if (!ticks[frame][1]) {
        fail("frame was not presented");
    }
    if (frame == LAST_FRAME) {
        finish();
    }
}

void BenchmarkReplay(void) {
    if (frame == REWIND) {
        ToggleReplay();
        if (!gAction_replay_mode) {
            fail("replay unavailable");
        }
        gPaused = 0;
        gPlay_direction = -1;
        gReplay_rate = -1.f;
    } else if (frame == RESUME) {
        ToggleReplay();
    }
}

// Follow the single-player startup sequence without the interactive menus.
void BenchmarkRace(void) {
    if (!SDL_getenv("DETHRACE_BENCHMARK_RUN")) {
        fail("use tools/benchmark_renderers.py to run on an isolated DATA copy");
    }
    poses = fopen("poses.csv", "w");
    if (!poses) {
        fail("opening poses.csv");
    }
    srand(7);
    // Some editions save a reduced viewport in DATA. Compare full-size views.
    gRender_indent = 0;
    gProgram_state.prog_status = eProg_idling;
    // MainGameLoop toggles the initial view once on the very first frame.
    gProgram_state.cockpit_on = SDL_getenv("DETHRACE_BENCHMARK_COCKPIT") == NULL;
    gProgram_state.mirror_on = 1;
    StartLoadingScreen();
    AboutToLoadFirstCar();
    SwitchToRealResolution();
    LoadCar(gBasic_car_names[eFrankie], eDriver_local_human, &gProgram_state.current_car,
        eFrankie, gProgram_state.player_name[eFrankie], &gOur_car_storage_space);
    SwitchToLoresMode();
    SetCarStorageTexturingLevel(&gOur_car_storage_space, GetCarTexturingLevel(), eCTL_full);
    gNet_mode = eNet_mode_none;
    InitGame(0);
    gCar_to_view = &gProgram_state.current_car;
    gProgram_state.prog_status = eProg_game_ongoing;
    srand(7);
    SelectOpponents(&gCurrent_race);
    LoadRaceInfo(0, &gCurrent_race);
    FillInRaceInfo(&gCurrent_race);
    DisposeRaceInfo(&gCurrent_race);
    LoadOpponentsCars(&gCurrent_race);
    InitRace();
    SortOpponents();
    gBenchmarkClock = 10000;
    srand(7);
    SetInitialPositions(&gCurrent_race);
    SwitchToRealResolution();
    srand(7);
    InitOpponents(&gCurrent_race);
    InitialiseCarsEtc(&gCurrent_race);
    SetInitialCopPositions();
    InitSoundSources();
    InitLastDamageArrayEtc();
    srand(7);
    DoRace();
    fail("race ended early");
}
