"""Run a DETHRACE_RENDER_BENCHMARK build on isolated copies of the game data."""

import argparse
import csv
import math
import os
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import tempfile


FIRST, REWIND, RESUME, LAST = 121, 350, 430, 445
CAPTURES = {150, 200, 250, 300, 350, 355, 400, 435}


def run(executable, data, output, renderer, resolution, cockpit):
    output.mkdir()
    with tempfile.TemporaryDirectory(dir=output) as temp:
        game = Path(temp)
        shutil.copytree(data, game / "DATA", copy_function=shutil.copyfile)
        settings = f"""[General]
Hires=1
Windowed=1
FPSLimit=0
[Display]
Resolution={resolution}
VSync=0
DrawDistance=4x
HDVehicleTextures=1
TextureFiltering=Mipmapped
Lighting=High
VehicleShadows=High
[HUD]
Style=Modern
Scale=100
SafeArea=3
"""
        (game / "dethrace.ini").write_text(settings, encoding="ascii")
        env = dict(os.environ, SDL_AUDIO_DRIVER="dummy", DETHRACE_ROOT_DIR=str(game),
                   DETHRACE_BENCHMARK_RUN="1")
        env.pop("DETHRACE_BENCHMARK_COCKPIT", None)
        if cockpit:
            env["DETHRACE_BENCHMARK_COCKPIT"] = "1"
        with (output / "run.log").open("wb") as log:
            result = subprocess.run([executable, "--renderer=" + renderer, "--window", "--no-bind",
                                     "-nocutscenes", "-nosound"], cwd=game, env=env, stdout=log,
                                    stderr=subprocess.STDOUT, timeout=180)
        if result.returncode:
            raise RuntimeError(f"{renderer} failed ({result.returncode}), see {output / 'run.log'}")
        for file in ("frames.csv", "poses.csv", "dethrace.ini"):
            (game / file).replace(output / file)
        for file in game.glob("frame-*.bmp"):
            file.replace(output / file.name)


def read_run(folder, resolution):
    log = (folder / "run.log").read_text(errors="replace").splitlines()
    if f"renderer: {folder.name}" not in (line.lower() for line in log):
        raise ValueError(f"Unexpected renderer in {folder}")
    with (folder / "frames.csv").open(newline="") as file:
        frames = list(csv.DictReader(file))
    poses = (folder / "poses.csv").read_text().splitlines()
    if len(poses) != LAST - FIRST + 1 or len(frames) != len(poses):
        raise ValueError(f"{folder} has an incomplete run")
    size = tuple(map(int, resolution.split("x")))
    times = {}
    fields = len(poses[0].split(","))
    for index, (row, pose) in enumerate(zip(frames, poses), FIRST):
        number, replay, clock, *values = pose.split(",")
        times[index] = int(clock)
        if (len(values) < 25 or (len(values) - 12) % 13 or len(values) + 3 != fields
                or not all(math.isfinite(float(v)) for v in values)):
            raise ValueError(f"Invalid transform data at {index} in {folder}")
        phase = "race" if index <= REWIND else "rewind" if index <= RESUME else "resume"
        if (int(number) != index or int(row["frame"]) != index or row["phase"] != phase
                or int(replay) != (phase == "rewind")):
            raise ValueError(f"Unexpected frame or replay state at {index} in {folder}")
        if row["capture"] != str(int(index in CAPTURES)):
            raise ValueError(f"Unexpected capture flag at {index} in {folder}")
        submit, render = float(row["submit_ms"]), float(row["render_ms"])
        gpu = float(row["gpu_ms"] or 0)
        if not (0 <= submit <= render < math.inf and 0 <= gpu < math.inf):
            raise ValueError(f"Invalid frame timing at {index} in {folder}")
        if row["capture"] == "1":
            with (folder / f"frame-{index}.bmp").open("rb") as file:
                header = file.read(26)
                if (len(header) != 26 or header[:2] != b"BM"
                        or struct.unpack_from("<I", header, 2)[0] != os.fstat(file.fileno()).st_size):
                    raise ValueError(f"Invalid screenshot at {index} in {folder}")
                width, height = struct.unpack_from("<ii", header, 18)
            if (width, abs(height)) != size:
                raise ValueError(f"Expected {resolution}, captured {width}x{abs(height)}")
    for index in range(FIRST + 1, LAST + 1):
        if REWIND < index <= RESUME:
            expected = times[REWIND] - (index - REWIND - 1) * 40
            if times[index] != expected:
                raise ValueError(f"Replay clock did not rewind correctly at {index} in {folder}")
        else:
            previous = REWIND if index == RESUME + 1 else index - 1
            if times[index] != times[previous] + 40:
                raise ValueError(f"Unexpected simulation step at {index} in {folder}")
    return frames, poses


def report(output, resolution):
    runs = {name: read_run(output / name, resolution) for name in ("software", "opengl")}
    for i, (cpu, gl) in enumerate(zip(runs["software"][1], runs["opengl"][1]), FIRST):
        if cpu != gl:
            left, right = cpu.split(","), gl.split(",")
            if len(left) != len(right):
                raise ValueError(f"Racer count differs at frame {i}. Inspect poses.csv")
            column = next(j for j, pair in enumerate(zip(left, right)) if pair[0] != pair[1])
            if column < 3:
                field = "Race time"
            elif column < 15:
                field = f"Camera transform component {column - 3}"
            else:
                slot, component = divmod(column - 15, 13)
                field = f"Racer slot {slot} " + (f"transform component {component - 1}" if component else "ID")
            raise ValueError(f"{field} differs at frame {i} (software {left[column]}, "
                             f"OpenGL {right[column]}). Inspect poses.csv")
    print(f"Matched {len(runs['software'][1])} poses at {resolution}. Times in ms (median / p95).")
    for renderer, (frames, _) in runs.items():
        for phase in ("race", "rewind"):
            # Skip loading, the camera transition, capture frames and return to play.
            samples = [f for f in frames if f["phase"] == phase and f["capture"] == "0"
                       and (151 <= int(f["frame"]) < 350 or 356 <= int(f["frame"]) < 430)]
            values = []
            for key in ("submit_ms", "render_ms", "gpu_ms"):
                series = [float(f[key]) for f in samples if f[key]]
                if series:
                    p95 = statistics.quantiles(series, n=100, method="inclusive")[94]
                    values.append(f"{key} {statistics.median(series):.2f} / {p95:.2f}")
            for key in ("texture_bytes", "buffer_bytes", "copied_pixels", "gl_draws"):
                median = statistics.median(int(f[key]) for f in samples)
                if median:
                    values.append(f"{key} {median:,.0f}")
            print(renderer, phase, len(samples), *values, sep="  ", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("data", type=Path, help="Path to the game's DATA folder")
    parser.add_argument("output", type=Path, help="New folder for both runs")
    parser.add_argument("--resolution", choices=["1280x720", "1920x1080", "2560x1440", "3840x2160"],
                        default="1920x1080")
    parser.add_argument("--cockpit", action="store_true")
    args = parser.parse_args()
    exe, data, output = (p.resolve() for p in (args.executable, args.data, args.output))
    if not exe.is_file() or exe.stem != "dethrace_benchmark":
        parser.error("Expected a dethrace_benchmark executable")
    if not data.is_dir() or data == output or data in output.parents:
        parser.error("Choose an existing DATA folder and an output path outside it")
    output.mkdir(parents=True)
    for renderer in ("opengl", "software"):
        run(exe, data, output / renderer, renderer, args.resolution, args.cockpit)
    report(output, args.resolution)


if __name__ == "__main__":
    main()
