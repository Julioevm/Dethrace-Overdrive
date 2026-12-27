#ifdef NDEBUG
#undef NDEBUG
#endif
#include "harness/display.h"
#include <assert.h>
#include <math.h>
#include <string.h>

static void timing(double fps) {
    double deadline = 0., now = 1.;
    int i;
    for (i = 0; i < fps; i++) {
        double wait = FrameWait(&deadline, now, fps);
        now += floor(wait * 1000. + 0.5) / 1000.;
        assert(fabs(now - (1. + i / fps)) <= 0.000501);
        now += 0.002;
    }
    assert(FrameWait(&deadline, 10., fps) == 0.);
    assert(FrameWait(&deadline, 10.001, 0.) == 0. && deadline == 0.);
}

static void hud(int width, int height) {
    static unsigned char pixels[3440 * 1440], ui[640 * 480], snapshot[640 * 480];
    int x = (width - height * 4 / 3) / 2;
    memset(pixels, 42, sizeof(pixels));
    DisplayHud(pixels, width, height, width, ui, 640, 480, 640, snapshot, 0, 0, 0);
    assert(ui[0] == 42);
    ui[0] = 77;
    pixels[width * height - 1] = 123;
    DisplayHud(pixels, width, height, width, ui, 640, 480, 640, snapshot, 1, 0, 0);
    assert(pixels[x] == 77 && pixels[width * height - 1] == 123);
    if (x > 0) {
        assert(pixels[x - 1] == 42);
    }
    memset(pixels, 42, sizeof(pixels));
    int sample = (height / 480) / 2;
    pixels[sample * width + sample] = 15;
    DisplayHud(pixels, width, height, width, ui, 640, 480, 640, snapshot, 0, 120, 110);
    assert(ui[0] == 15);
    ui[0] = 77;
    ui[120] = 88;
    DisplayHud(pixels, width, height, width, ui, 640, 480, 640, snapshot, 1, 120, 110);
    assert(pixels[0] == 77);
    assert(pixels[x + 120 * height / 480] == 88);
    if (x > 0) {
        assert(pixels[x] == 42);
    }
}

static void cockpit565(int virtual_width) {
    static unsigned short src[480][644], dst[480][1284];
    for (int y = 0; y < 480; ++y) {
        for (int x = 0; x < 640; ++x) {
            src[y][x] = x + 1;
        }
    }
    src[0][639] = 0xf81f; // Transparent magenta must survive projection.
    memset(dst, 0, sizeof(dst));
    DisplayCockpit565(dst[0], 1280, 1284, src[0], 640, 480, 644, virtual_width);
    assert(dst[0][1279] == 0xf81f);
    int right = 1280 - (148 * 1280 + virtual_width / 2) / virtual_width;
    assert(dst[0][right] == 493);
    assert(dst[479][640] >= 320 && dst[479][640] <= 322);
    src[0][492] = 900;
    DisplayCockpit565(dst[0], 1280, 1284, src[0], 640, 480, 644, virtual_width);
    assert(dst[0][right] == 900);
    src[0][492] = 493;
    DisplayCockpit565(dst[0], 1280, 1284, src[0], 640, 480, 644, virtual_width);
    for (int y = 0; y < 480; ++y) {
        assert(dst[y][1279] == src[y][639] && dst[y][1280] == 0);
        for (int x = 1; x < 1280; ++x) {
            assert(dst[y][x] >= dst[y][x - 1]);
        }
    }
}

static void cockpit(int width, int height) {
    static unsigned char pixels[3444 * 1440], overlay[644 * 480];
    int pitch = width + 4;
    int corner = 64 * height / 480;
    int half = 32 * height / 480;
    int centre = width / 2;
    memset(pixels, 42, sizeof(pixels));
    memset(overlay, 0, sizeof(overlay));
    memset(overlay, 11, 64);
    memset(overlay + 576, 12, 64);
    memset(overlay + 479 * 644 + 288, 13, 64);
    DisplayOverlay(pixels, width, height, pitch, overlay, 640, 480, 644, 0, NULL);
    // The corner artwork and central gauges scale with height.
    assert(pixels[corner - 1] == 11 && pixels[corner] == 42);
    assert(pixels[width - corner] == 12 && pixels[width - 1] == 12);
    unsigned char* bottom = pixels + (height - 1) * pitch;
    assert(bottom[centre - half] == 13 && bottom[centre + half] == 42);
    assert(pixels[height / 2 * pitch + centre] == 42);

    // Every row, including the windshield transition, covers exactly the scene.
    memset(overlay, 99, sizeof(overlay));
    DisplayOverlay(pixels, width, height, pitch, overlay, 640, 480, 644, 0, NULL);
    for (int y = 0; y < height; ++y) {
        assert(!memchr(pixels + y * pitch, 42, width));
        assert(pixels[y * pitch + width] == 42);
    }
}

static void insets(void) {
    static unsigned char pixels[1920 * 960], ui[644 * 480];
    unsigned char live[] = { 0, 1, 2, 3, 99, 4, 5, 6, 7, 99 };
    tDisplayInset inset = { 560, 20, 2, 1, 4, 2, 5, live };
    DisplaySampleInset(&inset, ui, 640, 480, 644);
    assert(ui[20 * 644 + 560] == 5 && ui[20 * 644 + 561] == 7);

    // Mirror follows the right-hand roof artwork. Index zero is opaque inside it.
    memset(pixels, 42, sizeof(pixels));
    DisplayOverlay(pixels, 1920, 960, 1920, ui, 640, 480, 644, 0, &inset);
    unsigned char* mirror = pixels + 40 * 1920 + 1760;
    assert(mirror[-1] == 42 && mirror[4] == 42);
    assert(!memcmp(mirror, live, 4) && !memcmp(mirror + 1920, live + 5, 4));

    // The map stays centred. A marker drawn after sampling covers the live pixels.
    ui[20 * 644 + 561] = 88;
    DisplayOverlay(pixels, 1920, 960, 1920, ui, 640, 480, 644, 1, &inset);
    unsigned char* map = pixels + 40 * 1920 + 1440;
    assert(map[0] == 0 && map[1] == 1 && map[1920] == 4 && map[1921] == 5);
    assert(map[2] == 88 && map[1923] == 88 && pixels[0] == 0);

    // At 1.5x scale the first classic column spans two output pixels.
    unsigned char fractional[] = { 1, 2, 3, 4, 5, 6, 99, 99 };
    inset = (tDisplayInset){ 1, 0, 4, 1, 8, 1, 8, fractional };
    DisplaySampleInset(&inset, ui, 640, 480, 644);
    DisplayOverlay(pixels, 960, 720, 960, ui, 640, 480, 644, 1, &inset);
    assert(pixels[1] == 1 && pixels[2] == 2 && pixels[3] == 3 && pixels[4] == 5);

    inset = (tDisplayInset){ 560, 20, 2, 1, 4, 2, 5, live };
    // Impact movement can shift part of the mirror outside the classic buffer.
    inset.x = -1;
    DisplaySampleInset(&inset, ui, 640, 480, 644);
    assert(ui[20 * 644] == 7 && ui[20 * 644 - 1] == 0);
}

static void draw_distance(void) {
    float classic = DisplayDrawScale(eDrawClassic, 0, 0);
    assert(classic == 1.f);
    assert(DisplayTrackRange(30.f, .25f, classic) == 7.5f);
    assert(DisplayModelThreshold(100.f, classic, 1) == 100.f);
    const tDrawDistance modes[] = { eDraw2x, eDraw4x, eDraw8x };
    for (int i = 0; i < 3; ++i) {
        float scale = DisplayDrawScale(modes[i], 0, 0);
        assert(scale == (float)(2 << i));
        assert(DisplayDrawScale(modes[i], 1, 0) == classic);
        assert(DisplayDrawScale(modes[i], 0, 1) == classic);
        assert(DisplayTrackRange(30.f * scale, .25f, scale) == 30.f * scale);
        // A 10-unit boundary at 4x switches at 40 on approach and 44 when receding.
        assert(DisplayModelThreshold(100.f, scale, 0) == 100.f * scale * scale);
        assert(fabsf(DisplayModelThreshold(100.f, scale, 1) - 121.f * scale * scale) < .002f);
        assert(DisplayModelThreshold(0.f, scale, 1) == 0.f);
        assert(DisplayModelThreshold(-1.f, scale, 1) == -1.f);
    }
}

static void renderer_selection(void) {
    tRendererBackend renderer;
    assert(DisplayParseRenderer("Auto", &renderer));
    assert(DisplayResolveRenderer(renderer, 0) == eRendererSoftware);
    assert(DisplayResolveRenderer(renderer, 1) == eRendererOpenGL);
    assert(DisplayParseRenderer("software", &renderer));
    assert(DisplayResolveRenderer(renderer, 1) == eRendererSoftware);
    assert(DisplayParseRenderer("openGL", &renderer));
    assert(DisplayResolveRenderer(renderer, 0) == eRendererOpenGL);
    assert(!DisplayParseRenderer("Vulkan", &renderer));
    assert(!DisplayParseRenderer("", &renderer));
    assert(renderer == eRendererOpenGL);
}

int main(void) {
    renderer_selection();
    {
        int x, y;
        float sx, sy;
        DisplayFitViewport(1920, 1080, 640, 480, &x, &y, &sx, &sy);
        assert(x == 240 && y == 0 && sx == 2.25f && sy == 2.25f);
        DisplayFitViewport(1920, 1080, 640, 400, &x, &y, &sx, &sy);
        assert(x == 96 && y == 0 && sx == 2.7f && sy == 2.7f);
        DisplayFitViewport(1280, 960, 640, 400, &x, &y, &sx, &sy);
        assert(x == 0 && y == 80 && sx == 2.f && sy == 2.f);
        DisplayFitViewport(3440, 1440, 640, 480, &x, &y, &sx, &sy);
        assert(x == 760 && y == 0 && sx == 3.f && sy == 3.f);
        DisplayFitViewport(800, 800, 640, 480, &x, &y, &sx, &sy);
        assert(x == 0 && y == 100 && sx == 1.25f && sy == 1.25f);
    }
    insets();
    draw_distance();
    tDisplayOptions options = { 0 };
    assert(DisplayRaceAspect(&options, 0, 1920, 1080) == 0.f);
    DisplayResolution(&options, "Desktop");
    DisplaySize(&options, 1920, 1080);
    assert(DisplayRaceAspect(&options, 0, 1920, 1080) == 16.f / 9.f);
    assert(DisplayRaceAspect(&options, 0, 1680, 720) == 21.f / 9.f);
    assert(DisplayRaceAspect(&options, 1, 1920, 1080) == 0.f);
    assert(DisplayRaceAspect(&options, 0, 960, 720) == 0.f);
    assert(DisplayRaceAspect(&options, 0, 800, 800) == 0.f);
    assert(DisplayRaceAspect(&options, 0, 0, 0) == 0.f);
    assert(options.width == 1920 && options.height == 1080);
    DisplayResolution(&options, "9999x9999");
    assert(options.width == 0);
    DisplayResolution(&options, "1280x720");
    assert(options.width == 1280 && options.height == 720);
    timing(60);
    timing(120);
    timing(144);
    cockpit(640, 480);
    cockpit(1920, 1080);
    cockpit(3440, 1440);
    cockpit565(640);
    cockpit565(853);
    cockpit565(1120);
    hud(1024, 768);
    hud(1920, 1080);
    hud(3440, 1440);
    return 0;
}
