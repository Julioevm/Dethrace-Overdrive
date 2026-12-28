#ifndef HARNESS_LIGHTS_H
#define HARNESS_LIGHTS_H

#include "brender.h"

// Four cars with headlights and brakes, plus the 25 active smoke slots.
typedef struct {
    br_matrix34 view_to_light;
    float left, bottom, right, top;
    float rgb[3];
} tSceneLight;

typedef struct {
    float projection_x, projection_y, near_z, far_z;
    // Zero strength uses the driver's material fog alone.
    float cue_range, cue_strength, cue_grey, material_density;
    int count;
    tSceneLight lights[33];
} tSceneLights;

// Heights are borrowed until the next vehicle reuses the shadow raster.
typedef struct {
    br_matrix34 view_to_light;
    float projection_x, projection_y, near_z, far_z;
    float left, bottom, right, top;
    float min_y, max_y, drop;
    const float* heights;
    int size, stride, soft;
} tVehicleShadowMap;

typedef void (*tDrawShadowMap)(const tVehicleShadowMap* map);

#endif
