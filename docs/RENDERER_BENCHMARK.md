# Comparing the race renderers

Build the optional benchmark in a separate directory with the project's normal SDL3 and BRender dependencies. This replaces the game entry point in that build. Leave the 3dfx patch enabled and installation disabled. The following example uses Windows, a multi-configuration generator and Python 3.

```powershell
cmake -S . -B build/render-bench -DDETHRACE_RENDER_BENCHMARK=ON
cmake --build build/render-bench --config Release --target dethrace
$exe = "build/render-bench/Release/dethrace_benchmark.exe"
$data = "C:/Games/Carmageddon/DATA"
python -B tools/benchmark_renderers.py $exe $data build/chase
python -B tools/benchmark_renderers.py $exe $data build/cockpit --cockpit
python -B tools/benchmark_renderers.py $exe $data build/uhd --resolution 3840x2160
```

Use your own DATA directory and a new output directory outside it. Each backend gets a temporary copy of DATA and a local INI. Allow space for one copy and 16 BMPs, up to about 510 MiB for the captures alone at 4K. Install optional HD vehicle packs beside the benchmark executable to include them. Keep the packs, game edition and game data identical between comparisons.

The runner requests 1280×720, 1920×1080 (default), 2560×1440 or 3840×2160 in a window. Leave the window and controls alone. It uses 4× visibility, mipmapping, High lighting and shadows, Modern HUD, no sound, no VSync and no frame cap. It starts the first race, accelerates after countdown, rewinds after frame 350 and resumes after frame 430. The simulation advances by 40 ms per step and skips the normal replay delay.

## Reading the results

Each backend directory contains a log, INI, eight screenshots, `poses.csv` and `frames.csv`. The runner checks the reported backend, frame sequence, rewind, capture sizes and exact agreement of the recorded race time, camera and racer transforms across all 325 frames. The benchmark clears the saved view indent and checks the software target dimensions before presentation. A mismatch stops the comparison and leaves the completed runs for diagnosis. Inspect the corresponding BMPs for visual differences. Matching transforms do not imply matching pixels, particles or palette effects.

The pose file lists frame number, replay flag, race time in milliseconds, 12 camera matrix entries and then each racer ID followed by its 12 matrix entries. Component and racer slot numbers start at zero. The [Splat Pack investigation](RENDERER_PLAN.md) traced mismatches at frames 201 and 342 to track geometry and material ordering. With both fixes, the first race matched at 1280×720 and 1920×1080. Exclude mismatched runs from timing comparisons.

The report uses 196 live and 73 rewind frames, excluding warm-up, transitions, captures and resumed play. It reports medians and inclusive 95th percentiles in milliseconds. Simulation and loading are outside the measured interval.

| Field | Measurement |
|---|---|
| `submit_ms` | CPU wall time from entering the render measurement to the pre-present hook, including any driver waits |
| `render_ms` | CPU wall time through return from rendering, including presentation |
| `gpu_ms` | OpenGL elapsed query before swap, collected at the end of the run if supported |
| `texture_bytes` | GL texture upload payloads or estimated SDL software frame and HUD message upload bytes |
| `buffer_bytes` | GL buffer data and subdata payloads |
| `copied_pixels` | Pixels copied inside GL via `glCopyTexSubImage2D` |
| `gl_draws` | GL array and indexed draw calls |

CPU and GPU intervals can overlap. Transfer counts exclude driver padding and allocation without initial data. Software GPU presentation time is unavailable. These measurements cannot establish sustained gameplay FPS.

## First Carmageddon race

Windows Release, Radeon RX 6650 XT, OpenGL 4.6, HD pack present. One run per view. Values are median / p95 in ms.

| View | Phase | Software render | GL submit | GL render | GL GPU |
|---|---|---:|---:|---:|---:|
| 1080p chase | Race | 53.23 / 57.70 | 2.08 / 2.54 | 2.12 / 2.92 | 1.43 / 3.15 |
| 1080p chase | Rewind | 49.06 / 61.78 | 1.14 / 1.54 | 1.18 / 1.57 | 0.66 / 1.12 |
| 1080p cockpit | Race | 56.39 / 75.84 | 3.20 / 3.58 | 3.24 / 3.63 | 1.89 / 3.70 |
| 1080p cockpit | Rewind | 71.61 / 74.02 | 2.97 / 3.14 | 3.01 / 3.19 | 1.61 / 2.96 |
| 1440p chase | Race | 89.27 / 95.92 | 2.12 / 2.69 | 2.17 / 3.29 | 1.46 / 3.89 |
| 1440p chase | Rewind | 80.56 / 105.73 | 1.18 / 1.51 | 1.25 / 1.70 | 0.94 / 1.71 |
| 4K chase | Race | 193.47 / 205.25 | 2.09 / 2.55 | 2.18 / 2.93 | 2.19 / 2.60 |
| 4K chase | Rewind | 168.59 / 229.16 | 1.12 / 1.59 | 1.25 / 2.37 | 1.09 / 2.31 |

Median live race counters per frame

| View | Software texture bytes | GL texture bytes | GL buffer bytes | GL copied pixels | GL draws |
|---|---:|---:|---:|---:|---:|
| 1080p chase | 8,294,400 | 2,793,472 | 611,472 | 4,147,200 | 932 |
| 1080p cockpit | 8,294,400 | 5,786,036 | 700,572 | 3,340,800 | 1,121 |
| 1440p chase | 14,745,600 | 2,793,472 | 611,472 | 7,372,800 | 932 |
| 4K chase | 33,177,600 | 2,793,472 | 611,472 | 16,588,800 | 932 |

See the [renderer plan](RENDERER_PLAN.md) for experiments and remaining coverage.
