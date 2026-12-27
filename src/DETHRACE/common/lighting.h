#ifndef DETHRACE_LIGHTING_H
#define DETHRACE_LIGHTING_H

#include "brender.h"
#include "harness/lights.h"

typedef struct {
    br_pixelmap *screen, *depth;
    tSceneLights* lights;
    br_matrix34 world_to_view;
    float fx, fy, numerator, offset, near_z, far_z;
} tLightingView;

int BeginSceneLights(tLightingView* view, br_camera* camera, br_matrix34* camera_to_world,
    br_pixelmap* screen, tSceneLights* lights);
int BeginLighting(tLightingView* view, br_camera* camera, br_matrix34* camera_to_world,
    br_pixelmap* screen, br_pixelmap* depth, const br_uint_8* palette);
void LightVehicle(tLightingView* view, br_matrix34* car_to_world, const br_bounds* bounds, int braking, float intensity);
void LightExplosion(tLightingView* view, const br_vector3* position, float strength);

#endif
