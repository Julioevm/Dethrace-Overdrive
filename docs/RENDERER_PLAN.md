# Renderer modernization

**Next session** — Profile the two widescreen cockpit uploads and measure whole-frame pacing with simulation enabled. Revisit phase 2 with an unmodified non-3dfx distribution.

Keep this checklist current. At the end of each session, update the next action above, check verified items and append the build, test evidence and remaining gaps below. Keep [renderer research](RENDERERS.md) and [player settings](CONFIGURATION.md#renderer-selection) in sync.

## Design

Keep BRender responsible for scene traversal, cameras, actors, models and materials. Preserve software as the visual reference and keep legacy 3dfx behavior selectable. Develop the shared features first on OpenGL, then add a single SDL3 GPU driver alongside the existing BRender drivers. Keep backend selection independent of graphics quality and avoid changing defaults before playtesting.

## Milestones

### 1. Renderer selection

- [x] Separate the selected backend from the legacy asset requirement. Preserve old INI files and `--opengl`.
- [x] Add launcher, INI and command-line selection with software as the default. Test preference round trips and resolution of Auto.
- [x] Verify software selection with conflicting legacy flags and a build without the 3dfx patch.
- [ ] Audit remaining OpenGL checks as features move over. Replace restrictions with capabilities for render targets, depth sampling, filtering and texture limits.

### 2. Standard game data

- [x] Generate a palette-indexed smoke texture when loading fails in experimental OpenGL. Verify startup with and without the original file.
- [x] Trigger a smoke column in a live race with the generated texture and inspect a chase-view capture.
- [x] Compare standard and 3dfx data for Carmageddon and Splat Pack. Check texture exceptions, missing resources and actual smoke appearance during races.

### 3. Native resolution and composition

- [ ] Trace framebuffer locks and palette updates against [the existing pipeline](RENDERING_PIPELINE.md). Separate the scene, mirror and HUD targets. Preserve menu fades and palette-only redraws.
- [x] Support selected window size and native drawable projection for full external OpenGL views. Check 4:3, 16:9 and 21:9 with classic overlays.
- [x] Widen the OpenGL cockpit and align the mirror, portrait and dashboard. Inspect the starting car in forward view at 4:3, 16:9 and 21:9.
- [x] Batch modern HUD shapes on GL, upload palette messages and restore the classic viewport after map and cockpit passes.
- [x] Check map transitions in both editions and rewind to live race transitions in Carmageddon.
- [x] Check fullscreen, resizing, menu clicks, cockpit side views, other cars, impacts and mirror toggles.
- [ ] Support independent inset resolution and fixed internal fullscreen resolution.

### 4. Distance and textures

- [x] Port 2×, 4× and 8× visibility and verify the map returns to 1×.
- [x] Check track columns, car detail switching and fog on a moving route.
- [x] Apply mip and bilinear flags to opaque, static GL track materials after palette conversion. Keep per-track smoothing exceptions.
- [x] Inspect transparency, animated signs, mip transitions and anisotropy across tracks.
- [x] Load 256 and 1024 pixel DHD1 maps on experimental OpenGL, retaining the original on failed reads.

### 5. Lighting and shadows

- [x] Share projected light volumes with software and apply headlights, brake glow and explosion flashes to visible scene depth on desktop GL.
- [x] Upload 96 and 192 pixel vehicle height maps and filter shadows against opaque track depth.
- [x] Check tunnel occlusion, explosions and palette powerups in motion.
- [x] Compare projected shadows and filtered shadow maps on bridges, multi-level roads and vehicles. Keep classic fallbacks. Test desktop GL and GLES.

### 6. Profiling and optimization

- [x] Measure fixed-camera rendering at 1080p, 1440p and 4K. Cache the dashboard projection and remeasure.
- [x] Capture a repeatable busy race and replay with matching camera, resolution and traffic. Record screenshots, CPU submission, OpenGL GPU time, frame-time percentiles and transfers.
- [ ] Evaluate 1080p at 60 and 120 fps, 1440p at 120 and 4K at 60 on identified hardware. Profile batching, persistent buffers, texture caching, deformable meshes and readbacks before optimizing.

### 7–9. SDL3 GPU and optional effects

- [ ] **7** — Prototype one BRender driver with device, shader, resource and presentation management. Evaluate offline shader compilation. Render a complete race including damage, particles, mirrors and UI.
- [ ] **8** — Validate Vulkan, D3D12 and Metal separately against the same visual and timing checks. Document platform fallbacks.
- [ ] **9** — Evaluate anti-aliasing, soft particles, ambient occlusion, bloom, water, reflections and decals. Keep post-processing separate from UI. Test Classic, Enhanced and Modern presets independently of backend selection.

## Session log

### 2026-12-28 — Splat Pack camera and collision checks

- At frame 201 the intended camera position and all six racer matrices matched. The camera's three-face obstruction query returned different faces near the vines. At frame 342 the player's water plane had already diverged at frame 339. The collision query encountered the pool and vines in different orders, changing which plane the car used.
- BRender now orders material groups by identifier, breaking ties by first use in the model. The same comparison groups faces and vertices. Track loading now prepares reverse faces for two-sided lit materials independently of the shade table setting. OpenGL previously skipped that step. Each change alone still produced frame 201 mismatches.
- Windows Release builds passed with and without the 3dfx patch. All 15 CTest cases and 10 benchmark tests passed. The [paired benchmark](RENDERER_BENCHMARK.md) matched the race time, camera and all six racers exactly across 325 frames in two Splat Pack runs at 1280×720, one at 1920×1080 and one Carmageddon run at 1280×720. The Splat Pack copy used generated smoke.

### 2026-12-28 — Manual playtesting

The player confirmed that the manual checks passed. The checklist reflects that report. Earlier entries describe the coverage at the time of each run.

### Matched race and replay benchmark

- Player feedback on the Windows OpenGL fix was positive. The AMD overlay was not independently verified.
- The [benchmark](RENDERER_BENCHMARK.md) matched the race clock, camera and all six racers for 325 frames per pair in the first Carmageddon race. Captures include the wall impact, rewind and return to driving. A fast wall impact exposed a null last attacker in crash earnings. Guard the driver lookup when no attacker exists.
- Added distance shading for extended desktop GL views after comparing the same street at 4×. Distant buildings now darken closer to the software reference. The sky and palette fog still differ. Separately sampled 108 scripted poses on nine city road sections at 1024×576, including forced white fog at samples 25–60. Spot checks at 28, 39 and 96 showed shadows below cars at crossings and underpasses. These were positioned cameras. A continuous drive with natural fog is still open.
- Tried copying only the depth rectangle of each vehicle shadow. Overlapping rectangles raised median 4K chase copies from 16,588,800 to 18,686,770 pixels per frame and 1080p cockpit render time from 3.13 to 3.27 ms. Retained the shared shadow depth copy.
- The isolated Splat Pack copy used generated smoke. Its saved view indent caused software to upload a classic 640×480 frame into a 1280×720 window. The benchmark now clears the indent and checks the actual software target. Verified full-resolution chase and replay captures. Across runs the camera can first differ at frame 201 despite identical racer matrices there. The first camera component was 0.479085892 in software and 0.453976363 in GL in the latest pair. Some earlier runs also diverged at frame 342. Investigate collision camera state and timing before publishing Splat Pack timings.
- Keep the platform clock running for replay and UI waits. Freezing it stalled software replay near frame 430. The benchmark now pauses its simulation clock during rewind and verifies the 40 ms step on return.
- Windows Release built with and without the 3dfx patch. All 15 CTest cases, 10 launcher tests and 10 benchmark tests passed. The final paired runs matched at 1080p chase and cockpit, 1440p chase and 4K chase. At 4K, OpenGL render p95 was 2.93 ms and GPU p95 was 2.60 ms. Measure frame pacing with simulation before claiming a gameplay frame rate.

### 2026-12-27 — Windows OpenGL presentation fix

- Reproduced the player's screenshot with the compensation shader disabled on the RX 6650 XT, driver 26.12.1. Compared the center of the menu via `glReadPixels` and desktop capture. At 1920×1080 both windowed Desktop and borderless changed 8, 16, 25 to 50, 71, 88. A 1280×720 window preserved them. Capturing the individual window with PrintWindow missed the shift.
- Default WGL selection gave 16-bit floating-point channels. Asking for an sRGB-capable window selected 8-bit unsigned normalized channels with `GL_FRAMEBUFFER_SRGB` still off. In the A/B probe both desktop-sized modes then preserved 8, 16, 25. Mean center luma went from 87.2 to 35.1, matching the game's 35.1. The specific driver or compositor component applying the conversion remains unidentified.
- Shared the Windows window creation code with the GL test. Removed the manual inverse shader, framebuffer copy and launcher toggle. Existing INI entries are harmless. Release rebuilt, 13 CTest and 9 launcher checks passed. The integrated probe confirmed the corrected format in both modes. Another window blocked the last desktop capture. The AMD overlay itself remains unverified.

### 2026-12-27 — Whole-screen brightness report

- Follow-up screenshot showed gray values 50, 71 and 88 where the pre-swap capture had 8, 16 and 25. This matches another sRGB encoding after rendering. The exact source remains unknown. Added optional `OpenGLCompensateSRGB` before swap with a framebuffer copy and explicit shader decode. Leave disabled on unaffected systems. The GL test verifies the three gray levels and blend state. Confirm the final appearance on the affected display.
- The 320×200 menu had 40 blank rows on each side vertically in the doubled 640×480 buffer. Fit the active 640×400 area and use the same bounds for mouse input. Verified the menu covers 1728×1080 at 1080p, previously 1440×900. Interactive mouse clicks still need testing.

- The player saw excessive brightness in menus and races. Using the saved Desktop settings on Windows, the main menu's mean 8-bit luma excluding bars was 52.3 in software and 53.5 in experimental OpenGL. The pre-swap capture did not reproduce a large brightness increase. Compare an affected screenshot or display photo with the captured frame before changing defaults.
- Added Display → OpenGL brightness (50–100%, default 100%) to the launcher. It affects the full experimental frame after HUD composition. At 80%, the same menu measured 42.6. Verified the full drawable, GL state restoration and launcher persistence. All 13 CTest and 9 launcher tests passed.

### 2026-12-27 — Selection and smoke initialization

- Built Windows Release with `cmake --build build --config Release --target dethrace dethrace_display_test`. Ran `ctest --test-dir build -C Release --output-on-failure` (12 passed) and `python -B -m unittest discover -s tests -p test_launcher.py` (9 passed).
- Tested a copy of Carmageddon data under `build/renderer-check` with `--window --no-bind -nocutscenes -nosound` on a Radeon RX 6650 XT. Without SMOKE.PIX, legacy mode returned the expected error and `--renderer=opengl` logged generated smoke. With the file restored, `--opengl` logged SMOKE.PIX. Both successful probes were stopped after 4.5 seconds.
- Both available local data sets contained SMOKE.PIX. Removing one file from a copy only tests the fallback. No in-race visual comparison or performance measurement yet. Both GL paths still share the legacy device setup in `pc-all/allsys.c`.

### 2026-12-27 — External OpenGL widescreen and race captures

- BRender draws directly into the GL drawable. The SDL viewport callback scales the main external pass to the drawable and restores the centred classic viewport for overlays. Camera aspect is restored before mirror rendering. Menu mouse coordinates now account for the viewport and pixel scale.
- Both GOG installations (CARMA and CARSPLAT) have SMOKE.PIX. Used an isolated CARMA copy and a temporary instrumented build to start a race, trigger a player smoke column and read back frames before swap. Local probe script and captures are under the ignored build directory. The regular Release binary was rebuilt without instrumentation.
- Examined 960×720 and 1680×720 with the original texture and 1280×720 with generated smoke. Wider views showed more street at the sides with consistent car proportions and centred instruments. Smoke was visible. These runs do not establish standard distribution compatibility, natural damage behavior, replay or mirror correctness.
- After the captures, kept the classic projection at exactly 4:3 and added viewport and aspect tests. Full Windows Release build succeeded. All 12 CTest checks and 9 launcher tests passed.

### 2026-12-27 — Widescreen cockpit and rear-view mirror

- Reused the software cockpit edge calculations for a 1280×480 RGB565 overlay. The windshield uses the drawable width and the original vertical camera framing. The mirror and portrait use right and left aligned classic viewports. The race text has a separate centred pass.
- A temporary local probe (build/cockpit-probe.py) switched the starting car to cockpit view with the mirror on. Inspected 960×720, 1280×720 and 1680×720 captures. Corrected stretched race labels and a detached portrait border. Rechecked the final border fix at 1680×720. The normal executable was rebuilt without the probe.
- New tests cover RGB565 transparency, padded strides, row coverage, mirror and instrument alignment. Windows Release build, 12 CTest checks and 9 launcher tests passed.
- The artwork is still classic. The two CPU overlay conversions and uploads per cockpit frame need profiling. Cars with different mirror positions, side views, GLES and in-motion transitions remain unverified.

### 2026-12-27 — HUD, textures, lighting and shadows

- The modern HUD now draws in chase, cockpit and map views. GPU batches reuse the SDL layout. Multiplayer, replay and legacy 3dfx retain the classic HUD. The map temporarily restores 1× distance. Verified all three extended distances using local race probes.
- On the first Carmageddon race, a 4× run loaded 60 replacement maps at 256 pixels and one at 1024. The mip filter applied to 115 materials. An 8× run exercised bilinear filtering. Compared framebuffer captures immediately before and after the light pass, including a forced brake light. A 1080p High shadow run showed changed road pixels under the cars. The local probes are ignored build artifacts.
- The [hidden GL test](../tests/opengl.c) checks sky rejection, depth lighting, both shadow resolutions, palette messages and GL state restoration. It skips on hosts without desktop GL 3.1. All 13 CTest checks ran and passed on Windows with a Radeon RX 6650 XT.
- The GL shader samples a depth copy. CPU code still builds the shadow maps. Lighting and shadow passes copy depth separately because cars draw between them. OpenGL ES retains classic lighting and shadows.

### 2026-12-27 — Fixed-camera rendering measurements

Windows Release on a Radeon RX 6650 XT, OpenGL 4.6. A local instrumented build (build/bench-probe.py) repeatedly called RenderAFrame at the start grid after countdown. Each mode had 12 warm-ups and 100 measured draws with 4× distance, mipmapping, HD vehicles, Modern HUD, frame cap and VSync off. Camera and simulation were held between draws. Opponent selection can vary between launches. These figures exclude simulation and are not gameplay frame rates.

| OpenGL resolution | High chase median / p95 (ms) | High cockpit median / p95 (ms) | Cockpit median before cache (ms) | Cockpit GPU query median (ms) |
|---|---:|---:|---:|---:|
| 1920×1080 | 3.11 / 3.44 | 4.06 / 4.39 | 5.01 | 2.17 |
| 2560×1440 | 2.68 / 3.16 | 4.07 / 4.33 | 5.03 | 2.25 |
| 3840×2160 | 3.07 / 3.33 | 4.06 / 4.36 | 4.95 | 2.56 |

High means both lighting and vehicle shadows set to High. Timings include swap. GL elapsed queries ended before swap and can overlap CPU work. Median CPU wall times before swap at 1080p were 3.08 ms in chase and 4.02 ms in cockpit. The corresponding software run requested 1080p and measured 52.14 and 58.05 ms including presentation. Its output size was not independently logged. Compare on a matched replay before drawing broader conclusions.

The cache stores only the source column for each overlay pixel. Both RGB565 layers still read live pixels every frame. This trades about 1.17 MiB for fewer per-frame divisions. Further profiling should measure uploads, map transitions and frame pacing.

### 2026-12-27 — Splat Pack, renderer fallback and moving replay

- The Splat Pack copy reported a saved view indent of 2 even when the render area occupied the full width. Using the actual view dimensions fixed side bars and portrait overlap. Checked chase, cockpit and map transitions at 1280×720, 4× visibility, Dynamic lighting and 96 pixel shadows, HUD scale 110% and safe area 5%. Six captures reported no GL errors. The test copy omitted SMOKE.PIX and loaded 98 replacement maps at 256 pixels and 68 filtered materials.
- Built Windows Release with the 3dfx patch enabled and disabled. Used an invalid platform name to stop after selection. Both `--opengl -novoodoo` and `-novoodoo --renderer=opengl` selected software. The disabled build warned and selected software for `--renderer=opengl`. All 13 CTest and 9 launcher tests passed on the regular build.
- A local instrumented run (`build/parts-probe.py`) accelerated through city traffic in Carmageddon, entered reverse playback at 9.6 seconds and resumed the race. Verified the classic tracking camera controls and restored Modern HUD. All four 1920×1080 captures reported no GL errors. Settings matched the High benchmark with VSync and frame limiting off, HUD scale 110% and safe area 5%.
- The menu cursor waited for 21 ms between updates, even when hidden. Experimental OpenGL replay now leaves pacing to `SynchronizeActionReplay`. Over 1.85 seconds of reverse playback, the race clock moved back 1.83 seconds after the fix and only 0.29 seconds before it. Other modes retain the previous cursor timing.

| RenderAFrame including presentation | Frames | Median (ms) | p95 (ms) |
|---|---:|---:|---:|
| Moving chase after fix | 946 | 3.09 | 3.36 |
| Rewind before fix | 87 | 20.42 | 21.84 |
| Rewind after fix | 563 | 2.78 | 3.79 |
| Resumed chase after fix | 189 | 2.98 | 3.29 |

These intervals exclude capture frames and simulation. Replay includes synchronization and uses a different camera. The moving chase median was close to the fixed 3.11 ms result on this short route. A matched cross-renderer benchmark is still outstanding.
