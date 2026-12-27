#include "dethrace_gt.h"
#include <math.h>
#include <stdio.h>

// The spinning tyre is a cylinder. Bodywork must stay outside it at full
// steering lock and with the suspension compressed.
static int TouchesWheel(const float* p) {
    for (int wheel = 0; wheel < 4; wheel++) {
        int front = wheel < 2;
        for (int lock = front ? -1 : 0; lock <= (front ? 1 : 0); lock++) {
            for (int lift = 0; lift <= 1; lift++) {
                float x = p[0] - (wheel % 2 ? .82f : -.82f);
                float y = p[1] - DETHRACE_GT_WHEEL_RADIUS - lift * .04f;
                float z = p[2] - (front ? -1.37f : 1.37f);
                float c = cosf(lock * .55f), s = sinf(lock * .55f);
                float along = x * c - z * s, across = x * s + z * c;
                if (fabsf(along) < .12f && y * y + across * across < DETHRACE_GT_WHEEL_RADIUS * DETHRACE_GT_WHEEL_RADIUS) {
                    return 1;
                }
            }
        }
    }
    return 0;
}

static int BodyClearsWheels(const DethraceGtTriangle* triangle) {
    enum { STEPS = 48 };
    for (int i = 0; i <= STEPS; i++) {
        for (int j = 0; i + j <= STEPS; j++) {
            float a = (float)i / STEPS, b = (float)j / STEPS, p[3];
            for (int axis = 0; axis < 3; axis++) {
                p[axis] = triangle->p[0][axis] * (1 - a - b) + triangle->p[1][axis] * a + triangle->p[2][axis] * b;
            }
            if (TouchesWheel(p)) {
                printf("Bodywork clips a wheel at %.3f %.3f %.3f\n", p[0], p[1], p[2]);
                return 0;
            }
        }
    }
    return 1;
}

int main(void) {
    int parts[5] = { 0 };
    int roles[3] = { 0 };
    if (DETHRACE_GT_TRIANGLE_COUNT >= 500 || DETHRACE_GT_WHEEL_COUNT != 4) {
        return 1;
    }
    for (int i = 0; i < DETHRACE_GT_TRIANGLE_COUNT; i++) {
        const DethraceGtTriangle* triangle = &gDethraceGtTriangles[i];
        if (triangle->part > 4 || triangle->role > 2) {
            return 1;
        }
        if (!triangle->part && !BodyClearsWheels(triangle)) {
            return 1;
        }
        parts[triangle->part]++;
        roles[triangle->role]++;
        for (int vertex = 0; vertex < 3; vertex++) {
            float x = triangle->p[vertex][0];
            float y = triangle->p[vertex][1];
            float z = triangle->p[vertex][2];
            if (!isfinite(x) || !isfinite(y) || !isfinite(z)) {
                return 1;
            }
            if (!triangle->part) {
                // Bodywork stays inside the existing Test Drive collider and
                // the wheels are local geometry around their hub.
                if (x < -.95f || x > .95f || y < .18f || y > 1.27f || z < -2.15f || z > 2.16f) {
                    return 1;
                }
            } else if (x * x + y * y + z * z > .13f) {
                return 1;
            }
        }
    }
    for (int wheel = 1; wheel <= 4; wheel++) {
        if (parts[wheel] != 42) {
            return 1;
        }
    }
    if (parts[0] != 300 || roles[1] == 0 || roles[2] == 0) {
        return 1;
    }
    printf("Dethrace GT: %d triangles (%d body, %d wheels), roles %d/%d/%d\n",
        DETHRACE_GT_TRIANGLE_COUNT, parts[0], parts[1] + parts[2] + parts[3] + parts[4],
        roles[0], roles[1], roles[2]);
    return 0;
}
