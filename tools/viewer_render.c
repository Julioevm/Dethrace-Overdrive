#include <math.h>
#include <stdint.h>
#include <stdlib.h>

// Orthographic, depth-tested triangles for the Tk model viewer.
typedef struct {
    float x, y, z, u, v;
} Vertex;

typedef struct {
    Vertex p[3];
    int width, height;
    const unsigned char* pixels;
    unsigned char colour[3];
    unsigned char rgba;
} Triangle;

#ifdef _WIN32
__declspec(dllexport)
#endif
int render(unsigned char* rgb, int w, int h, const Triangle* triangles, int count,
    const unsigned char* palette, int wire) {
    float* depth = calloc((size_t)w * h, sizeof(float));
    if (!depth)
        return 0;
    for (int i = 0; i < w*h; i++) {
        depth[i] = -INFINITY;
        rgb[3*i] = 23;
        rgb[3*i+1] = 24;
        rgb[3*i+2] = 25;
    }
    for (int i = 0; i < count; i++) {
        const Triangle* t = triangles + i;
        Vertex a = t->p[0], b = t->p[1], c = t->p[2];
        float ux = b.x-a.x, uy = b.y-a.y, uz = b.z-a.z;
        float vx = c.x-a.x, vy = c.y-a.y, vz = c.z-a.z;
        float nx = uy*vz-uz*vy, ny = uz*vx-ux*vz, nz = ux*vy-uy*vx;
        if (fabsf(nz) < 0.0001f)
            continue;
        float light = .65f + .35f*fabsf(.4f*nx+.6f*ny-.69f*nz)/sqrtf(nx*nx+ny*ny+nz*nz);
        int left = (int)fmaxf(0, fminf(a.x, fminf(b.x,c.x)));
        int right = (int)fminf(w-1, fmaxf(a.x, fmaxf(b.x,c.x)));
        int top = (int)fmaxf(0, fminf(a.y, fminf(b.y,c.y)));
        int bottom = (int)fminf(h-1, fmaxf(a.y, fmaxf(b.y,c.y)));
        for (int y = top; y <= bottom; y++) {
            for (int x = left; x <= right; x++) {
                float dx = x+.5f-a.x, dy = y+.5f-a.y;
                float s = (dx*vy-dy*vx)/nz, r = (dy*ux-dx*uy)/nz, q = 1-s-r;
                int index = y*w+x;
                float z = a.z+s*uz+r*vz;
                if (q < 0 || s < 0 || r < 0 || z <= depth[index])
                    continue;
                const unsigned char* colour = t->colour;
                if (t->pixels) {
                    float u = q*a.u+s*b.u+r*c.u, v = q*a.v+s*b.v+r*c.v;
                    int tx = (int)((u-floorf(u))*t->width) % t->width;
                    int ty = (int)((v-floorf(v))*t->height) % t->height;
                    int offset = ty*t->width+tx;
                    if (t->rgba) {
                        colour = t->pixels + 4*offset;
                        if (colour[3] < 128)
                            continue;
                    } else {
                        int pixel = t->pixels[offset];
                        if (!pixel)
                            continue;
                        colour = palette + 4*pixel + 1;
                    }
                }
                depth[index] = z;
                unsigned char* out = rgb + 3*index;
                for (int j = 0; j < 3; j++)
                    out[j] = (unsigned char)(light*colour[j]);
                if (wire && fminf(q,fminf(s,r)) < .035f) {
                    out[0] = 255;
                    out[1] = 202;
                    out[2] = 34;
                }
            }
        }
    }
    free(depth);
    return 1;
}
