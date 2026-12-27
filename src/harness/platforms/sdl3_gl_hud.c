#include "sdl3_gl_hud.h"
#include "sdl3_gl.h"
#include <stddef.h>
#include <string.h>

// The game has one GL context. BRender loads GLAD when it opens the device.
typedef struct {
    SDL_FPoint pos;
    SDL_Color colour;
    SDL_FPoint uv;
} HudVertex;

static struct {
    GLuint program, vao, vbo, texture;
    GLint scale;
    bool failed;
    HudVertex vertices[6 * 2048];
    int count;
    int texture_width, texture_height;
    SDL_Color pixels[640 * 480];
} batch;

void GLHudDestroy(void) {
    if (batch.program) {
        glDeleteProgram(batch.program);
        glDeleteVertexArrays(1, &batch.vao);
        glDeleteBuffers(1, &batch.vbo);
        glDeleteTextures(1, &batch.texture);
    }
    memset(&batch, 0, sizeof(batch));
}

int GLHudReady(void) {
    if (batch.program || batch.failed) {
        return batch.program != 0;
    }
    if (!glCreateProgram || !glGenVertexArrays) {
        return 0;
    }
    const char* version = strstr((const char*)glGetString(GL_VERSION), "OpenGL ES")
        ? "#version 300 es\nprecision highp float;\n" : "#version 140\n";
    batch.program = glCreateProgram();
    GLint linked = 0;
    if (batch.program && GLAttachShader(batch.program, GL_VERTEX_SHADER, version,
        "in vec2 pos; in vec4 colour; in vec2 uv; uniform vec2 scale;"
        "out vec4 tint; out vec2 texcoord;"
        "void main(){ gl_Position=vec4(pos*scale+vec2(-1,1),0,1); tint=colour; texcoord=uv; }")
        && GLAttachShader(batch.program, GL_FRAGMENT_SHADER, version,
        "in vec4 tint; in vec2 texcoord; uniform sampler2D messages; out vec4 result;"
        "void main(){ result=texcoord.x<0.0 ? tint : texture(messages,texcoord); }")) {
        glBindAttribLocation(batch.program, 0, "pos");
        glBindAttribLocation(batch.program, 1, "colour");
        glBindAttribLocation(batch.program, 2, "uv");
        glLinkProgram(batch.program);
        glGetProgramiv(batch.program, GL_LINK_STATUS, &linked);
    }
    if (!linked) {
        SDL_Log("Unable to initialize OpenGL HUD. Using classic instruments.");
        GLHudDestroy();
        batch.failed = true;
        return 0;
    }
    batch.scale = glGetUniformLocation(batch.program, "scale");
    GLint vao, vbo;
    glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &vao);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &vbo);
    glGenTextures(1, &batch.texture);
    glGenVertexArrays(1, &batch.vao);
    glGenBuffers(1, &batch.vbo);
    glBindVertexArray(batch.vao);
    glBindBuffer(GL_ARRAY_BUFFER, batch.vbo);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, sizeof(HudVertex), (void*)offsetof(HudVertex, pos));
    glVertexAttribPointer(1, 4, GL_UNSIGNED_BYTE, GL_TRUE, sizeof(HudVertex), (void*)offsetof(HudVertex, colour));
    glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, sizeof(HudVertex), (void*)offsetof(HudVertex, uv));
    for (int i = 0; i < 3; ++i) {
        glEnableVertexAttribArray(i);
    }
    glBindVertexArray(vao);
    glBindBuffer(GL_ARRAY_BUFFER, vbo);
    return 1;
}

static void append_quad(HudVertex a, HudVertex b, HudVertex c, HudVertex d) {
    if (batch.count + 6 <= (int)SDL_arraysize(batch.vertices)) {
        HudVertex vertices[] = { a, b, c, a, c, d };
        memcpy(batch.vertices + batch.count, vertices, sizeof(vertices));
        batch.count += 6;
    }
}

void GLHudQuad(SDL_FPoint a, SDL_FPoint b, SDL_FPoint c, SDL_FPoint d, SDL_Color colour) {
    SDL_FPoint solid = { -1, -1 };
    append_quad((HudVertex){ a, colour, solid }, (HudVertex){ b, colour, solid },
        (HudVertex){ c, colour, solid }, (HudVertex){ d, colour, solid });
}

void GLHudMessage(SDL_FRect rect) {
    float x = rect.x, y = rect.y, r = x + rect.w, b = y + rect.h;
    append_quad((HudVertex){ { x, y }, { 0 }, { 0, 0 } }, (HudVertex){ { r, y }, { 0 }, { 1, 0 } },
        (HudVertex){ { r, b }, { 0 }, { 1, 1 } }, (HudVertex){ { x, b }, { 0 }, { 0, 1 } });
}

static void update_messages(const br_pixelmap* canvas, SDL_Rect bounds, const br_colour* palette) {
    int w = bounds.w, h = bounds.h;
    for (int y = 0; y < h; ++y) {
        const Uint8* row = (const Uint8*)canvas->pixels + (bounds.y + y) * canvas->row_bytes + bounds.x;
        for (int x = 0; x < w; ++x) {
            br_colour c = palette[row[x]];
            batch.pixels[y * w + x] = (SDL_Color){ BR_RED(c), BR_GRN(c), BR_BLU(c), row[x] ? 255 : 0 };
        }
    }
    if (batch.texture_width != w || batch.texture_height != h) {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, batch.pixels);
        batch.texture_width = w;
        batch.texture_height = h;
    } else {
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, batch.pixels);
    }
}

void GLHudSubmit(int width, int height, const br_pixelmap* messages, SDL_Rect bounds, const br_colour* palette) {
    tGLState state;
    GLSaveState(&state);
    glBindTexture(GL_TEXTURE_2D, batch.texture);
    if (messages && palette && bounds.w > 0 && bounds.h > 0 && bounds.w <= 640 && bounds.h <= 480) {
        update_messages(messages, bounds, palette);
    }
    glViewport(0, 0, width, height);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glUseProgram(batch.program);
    glUniform2f(batch.scale, 2.f / width, -2.f / height);
    glBindVertexArray(batch.vao);
    glBindBuffer(GL_ARRAY_BUFFER, batch.vbo);
    glBufferData(GL_ARRAY_BUFFER, batch.count * sizeof(HudVertex), batch.vertices, GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, batch.count);
    batch.count = 0;

    GLRestoreState(&state);
}

// Apply once after all scene, menu and HUD draws without changing display gamma.
void GLFrameBrightness(int width, int height, int percent) {
    if (percent < 50 || percent >= 100 || width <= 0 || height <= 0 || !GLHudReady()) {
        return;
    }
    SDL_Color black = { 0, 0, 0, (Uint8)(((100 - percent) * 255 + 50) / 100) };
    GLHudQuad((SDL_FPoint){ 0, 0 }, (SDL_FPoint){ width, 0 },
        (SDL_FPoint){ width, height }, (SDL_FPoint){ 0, height }, black);
    GLHudSubmit(width, height, NULL, (SDL_Rect){ 0 }, NULL);
}
