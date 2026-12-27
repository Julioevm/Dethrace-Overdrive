"""Build the viewer and game HD packs from installed vehicle textures."""
import argparse
import hashlib
from pathlib import Path
import subprocess

from PIL import Image
from launcher import EDITIONS, Preferences, config_path, detect_game
from vehicle import catalog, load_car, palette_for, textures


def game_texture(image, rgb):
    # BRender uses square indexed textures. Preserve the normalized UVs and
    # reserve index zero exclusively for the original transparency mask.
    size = 1024 if max(image.size) > 256 else 256
    if image.size != (size, size):
        image = image.resize((size, size), Image.Resampling.LANCZOS)
    palette = Image.new("P", (1, 1))
    palette.putpalette(rgb[3:6] + rgb[3:])
    indexed = image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)
    indexed = indexed.point([1] + list(range(1, 256)))
    indexed.paste(0, mask=image.getchannel("A").point([255]*128 + [0]*128))
    return b"DHD1" + indexed.tobytes()


def generate(binary, output, cache):
    source, scaled = cache / "source", cache / "scaled"
    for folder in (source, scaled):
        folder.mkdir(parents=True, exist_ok=True)
    jobs = {}
    prefs = Preferences(config_path())
    for edition in EDITIONS:
        game = detect_game(prefs, output / "dethrace", edition)
        if not game:
            print("No installation found for", edition)
            continue
        data = game / "DATA"
        pal = palette_for(data)
        rgb = b"".join(pal[i+1:i+4] for i in range(0, len(pal), 4))
        for car, assets in catalog(data, edition).items():
            _, faces = load_car(car, assets, pal)
            used = {face[3] for face in faces}
            folder = output / "texture-packs" / "HD" / edition / car.stem
            folder.mkdir(parents=True, exist_ok=True)
            for filename in assets[1]:
                for name, tex in textures(data / "PIXELMAP" / filename):
                    if tex not in used:
                        continue
                    stem = name.decode("latin1").split(".")[0]
                    if not stem or any(c in stem for c in "/\\:"):
                        raise ValueError(name)
                    w, h, pixels = tex
                    image = Image.frombytes("P", (w, h), pixels)
                    image.putpalette(rgb)
                    key = hashlib.sha256(rgb + str(image.size).encode() + pixels).hexdigest() + ".png"
                    if not (scaled / key).exists():
                        image.convert("RGB").save(source / key)
                    jobs[folder / (stem + ".png")] = (key, tex, rgb)
    keys = {job[0] for job in jobs.values()}
    print(len(jobs), "textures,", len(keys), "unique", flush=True)
    if any(not (scaled / k).exists() for k in keys):
        subprocess.run([binary, "-i", source, "-o", scaled, "-n", "realesrgan-x4plus",
                        "-s", "4", "-f", "png"], check=True)
    for path, (key, (w, h, pixels), rgb) in jobs.items():
        with Image.open(scaled / key) as result:
            if result.size != (4*w, 4*h):
                raise ValueError(path)
            image = result.convert("RGBA")
        mask = Image.frombytes("L", (w, h), pixels).point([0] + [255]*255)
        image.putalpha(mask.resize(image.size, Image.Resampling.NEAREST))
        image.save(path)
        path.with_suffix(".idx").write_bytes(game_texture(image, rgb))
    print("Wrote", len(jobs), "PNG and indexed pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, default=Path("build/hd-cache"))
    args = parser.parse_args()
    generate(args.binary.resolve(), args.output.resolve(), args.cache.resolve())
