#ifndef HARNESS_DISPLAY_H
#define HARNESS_DISPLAY_H

typedef enum {
    eRendererAuto,
    eRendererSoftware,
    eRendererOpenGL
} tRendererBackend;

int DisplayParseRenderer(const char* value, tRendererBackend* renderer);
tRendererBackend DisplayResolveRenderer(tRendererBackend renderer, int emulate_3dfx);

typedef enum {
    eVehicleShadowsClassic,
    eVehicleShadowsDynamic,
    eVehicleShadowsHigh
} tVehicleShadows;

typedef enum {
    eLightingClassic,
    eLightingDynamic,
    eLightingHigh
} tLightingQuality;

typedef enum {
    eDrawClassic,
    eDraw2x = 2,
    eDraw4x = 4,
    eDraw8x = 8
} tDrawDistance;

typedef enum {
    eFilterClassic,
    eFilterMipmapped,
    eFilterBilinear
} tTextureFilter;

typedef struct {
    int monitor;
    int vsync;
    int desktop;
    int scene_enabled;
    int match_insets;
    int width;
    int height;
    tVehicleShadows vehicle_shadows;
    tLightingQuality lighting;
    tDrawDistance draw_distance;
    tTextureFilter texture_filter;
    int hd_vehicle_textures;
    int gl_brightness;
} tDisplayOptions;

float DisplayRaceAspect(const tDisplayOptions* options, int legacy, int width, int height);
void DisplayFitViewport(int width, int height, int logical_width, int logical_height,
    int* x, int* y, float* scale_x, float* scale_y);
float DisplayDrawScale(tDrawDistance distance, int map, int legacy_3dfx);
float DisplayTrackRange(float far_plane, float factor, float scale);
float DisplayModelThreshold(float minimum_squared, float scale, int switching_to_coarser);
void DisplayResolution(tDisplayOptions* options, const char* value);
void DisplaySize(tDisplayOptions* options, int desktop_width, int desktop_height);
double FrameWait(double* deadline, double now, double fps);

typedef struct {
    int x, y, w, h; // Classic coordinates
    int width, height, pitch;
    const unsigned char* pixels;
} tDisplayInset;

// Sample the live view before the legacy instruments or map markers are drawn.
void DisplaySampleInset(const tDisplayInset* inset, unsigned char* ui, int w, int h, int stride);
void DisplayCockpit565(unsigned short* dst, int width, int pitch, const unsigned short* src,
    int w, int h, int stride, int virtual_width);
void DisplayOverlay(unsigned char* scene, int width, int height, int pitch,
    const unsigned char* ui, int w, int h, int stride, int map, const tDisplayInset* inset);

// Sample the centre of the race view for legacy HUD drawing. Composite
// only pixels changed by the HUD back onto the full-resolution image.
// The optional upper-left region uses the scene origin at the same scale.
void DisplayHud(unsigned char* scene, int width, int height, int pitch,
    unsigned char* hud, int w, int h, int stride, unsigned char* snapshot, int composite, int corner_width, int corner_height);

#endif
