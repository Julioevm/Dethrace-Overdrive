# Dethrace renderer research

These notes cover the main game. [Configuration](CONFIGURATION.md) describes the current display settings and their limits. The porting ideas below are proposals based on source inspection.

## Current rendering paths

See the [implementation checklist and session log](RENDERER_PLAN.md) for milestones and verification. The experimental `--renderer=opengl` path uses the same OpenGL driver with a generated smoke fallback. See [renderer selection](CONFIGURATION.md#renderer-selection) for precedence.

Use the [paired race benchmark](RENDERER_BENCHMARK.md) to compare software and experimental OpenGL at matching camera and vehicle positions. With extended visibility, desktop GL uses the track's depth table parameters to supplement material fog. The pass shares the light depth texture, accounts for existing exponential attenuation and skips sky pixels. It runs before HUD composition. Classic range, maps and mirrors keep their existing shading.

The default BRender software path draws into an 8-bit indexed framebuffer. SDL3 presents the result. The hardware path uses BRender's OpenGL driver with the game's 3dfx mode. Select it with `--opengl` or `Emulate3DFX = 1` under `[General]`.

[Driver registration](../src/DETHRACE/main.c) · [Device selection](../src/DETHRACE/pc-all/allsys.c) · [Settings and startup checks](../src/harness/harness.c)

SDL3 requests OpenGL 3.1 core and falls back to OpenGL ES 3.0. The driver already uses shaders. Check both profiles when adding effects.

On Windows both GL modes request an sRGB-capable window before context creation, retrying with the default format if window creation fails. Keep `GL_FRAMEBUFFER_SRGB` disabled because the game supplies encoded colors. On the tested Radeon, this avoids a floating-point window surface that received an extra sRGB conversion when the client filled the desktop. Test presentation with a desktop capture as well as a back-buffer read. A window smaller than the monitor can hide the problem.

[SDL3 platform](../src/harness/platforms/sdl3.c) · [BRender shaders](../lib/BRender-v1.3.2/drivers/glrend/shader_brender.c)

## Asset requirements

Legacy 3dfx mode checks for `DATA/PIXELMAP/SMOKE.PIX` and treats a failed load as fatal. Software mode draws smoke directly into the framebuffer. Both OpenGL modes use a blended polygon.

[Startup check](../src/harness/harness.c) · [Blend material setup](../src/DETHRACE/common/init.c)

The game can read per-track texture exceptions. These control tiling, mipmaps and filtering. The 3dfx preparation code handles 8-bit textures, attaches the render palette and can resize textures to powers of two. It also handles transparency and black palette entries.

[Track exceptions](../src/DETHRACE/common/world.c) · [Texture preparation and material flags](../src/DETHRACE/common/utility.c)

The full differences between game distributions remain open. Compare file manifests and texture contents before assuming the smoke texture is the only difference.

## Experimental OpenGL

These features are opt-in. The software and legacy 3dfx renderers remain available.

| Feature | Implementation | Remaining checks |
|---|---|---|
| Visibility | [RaceDrawScale](../src/DETHRACE/common/graphics.c) extends the main camera, track columns and car detail thresholds. The map and mirror keep their original clipping distances. | Fog, large tracks, replay and distant geometry at 8×. |
| Track filtering | [Track setup](../src/DETHRACE/common/world.c) sets BRender mip interpolation on opaque static materials. [GLRend](../lib/BRender-v1.3.2/drivers/glrend/v1model.c) resolves the palette and generates mip levels. | Animated surfaces and per-track filtering exceptions across editions. |
| Vehicle packs | [DHD1 loading](../src/DETHRACE/common/vehicle_pack.c) runs after original map preparation and before material binding. It attaches the render palette to 256 and 1024 pixel replacements. | Missing and malformed packs, damage, opponent textures and Splat Pack. |
| Composition | [SDL viewports](../src/harness/platforms/sdl3.c) widen the main view and anchor the cockpit mirror and portrait. [The HUD](../src/harness/platforms/sdl3_hud.c) shares layout and shapes across SDL and a [GL batch](../src/harness/platforms/sdl3_gl_hud.c). The map uses the same safe-area layout. | Resize, monitor changes, cockpit side views, replays and palette fades. |
| Lighting | [Shared light selection](../src/DETHRACE/common/lighting.c) projects bounded light volumes. The [desktop GL pass](../src/harness/platforms/sdl3_gl.c) reconstructs visible positions from a GPU depth copy. | Thin walls can leak light. Check tunnels, explosions and palette powerups. |
| Shadows | The [CPU projection](../src/DETHRACE/common/shadow.c) rasterizes the deformed mesh into a 96 or 192 pixel height map. Desktop GL filters this map against opaque track depth. | Bridges, jumps, overlapping shadows and upload cost. |

Lighting and shadows use the main view only. Both fall back to classic behavior on OpenGL ES or when single-sample depth copying is unavailable. The [OpenGL test](../tests/opengl.c) uses a hidden desktop context and skips when one cannot be created.

## Backend options

For native Vulkan, Direct3D 12 and Metal support, investigate a single [SDL3 GPU](https://wiki.libsdl.org/SDL3/CategoryGPU) driver alongside the existing [BRender drivers](../lib/BRender-v1.3.2/drivers/CMakeLists.txt). Reuse scene, camera and material logic. Budget for shader variants, texture uploads, depth handling, presentation and palette effects. Compute shaders could help with larger light or particle counts.

Measure frame times on the same busy race at the same resolution before choosing a backend for performance. Check CPU submission time, GPU time and texture transfers to see whether batching or keeping resources on the GPU would help. Compare screenshots and frame times across chase, cockpit, mirror, map and replay views.
