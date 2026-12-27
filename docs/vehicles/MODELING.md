# Modelling low-poly vehicles

How the [Dethrace GT](../../assets/vehicles/README.md) was made, written as a
recipe for the next car. The working example is
[`tools/build_dethrace_gt.py`](../../tools/build_dethrace_gt.py).

Before building the mesh, see [Designing a combat car](DESIGN.md) for
examples from the original vehicles and guidance on armour, blades, spikes
and wear.

## The main idea

**Build the car as one closed shell, then add details to it.** Bumpers, lips,
wheel wells and the cabin are bands of the same surface and share their edges.
They are not boxes placed near the body. Separate boxes were what made the
first GT look wrong: its splitter floated below the nose, and its flanks ran
straight through the tyres.

The style comes from a few choices:

- Large flat facets with flat shading. Keep the sharp edges when adding textures.
- A base colour for each material, with textures on selected panels and dark
  trim separating painted areas.
- Shape before detail: spend triangles on the silhouette, arches and bumper
  corners. Draw grilles, lamps and stripes as flat shapes.
- Eight-sided wheels with a simple marker so rotation is visible.

## Fixed constraints

| Constraint | GT value |
| --- | --- |
| Axes | `+X` right, `+Y` up, `-Z` nose |
| Triangle budget | under 500 (GT: 300 body + 4 x 42 wheels) |
| Body limits | x within ±.95, y .18 to 1.27, z -2.15 to 2.16 |
| Wheel hubs | x ±.82, y .32, z ±1.37 |
| Wheel size | radius .32, half-width .12 |
| Front steering | up to ±.55 radians |

The hubs come from the physics setup in `circuit.c`, so design the body around
them. Wheels are separate parts with their origin at the hub.

## Recipe

### 1. Start with the wheels

Place the wheels first and leave room for the steered tyre and some suspension
travel. The GT arch is a simple trapezoid with its top at y .69, and the well
reaches inwards to x .50. Its clearance is tested with .04 of compression.

### 2. Define a few shared lines

Name the main heights and edge lines once and reuse them everywhere:

- **Floor and sill:** a dark band at the same height around the whole car.
- **Belt line:** the top of the flanks.
- **Deck edge:** where the bonnet, cabin and boot meet the shoulders.

Make flanks and side windows planar by calculating x from height alone
(`flank(y)` and `cabin(y)`). Pillars can then lie on the glass without clipping.

### 3. Wrap the bumpers from arch to arch

Describe each end as a stack of rings from floor to bonnet or boot. Each ring
has a height, a corner x and a corner z. Its ends land on the wheel-arch edge.
Joining neighbouring rings gives four bands:

1. **Lip** (dark), continuing the sill.
2. **Bumper** (paint), the part that sticks out furthest or close to it.
3. **Shadow gap** (dark), a narrow step back towards the body.
4. **Lamp panel** (paint), leaning back to the bonnet or boot edge.

The angled corner is what makes the bumper look wrapped around the car. The
narrow shadow gap makes it read as a separate part while the mesh stays joined.

### 4. Close the shell

Add the flanks, shoulders, bonnet, boot, cabin, wheel wells and floor using the
same edge points. Start the cabin on the deck edge itself so there is no gap.
Then call `require_closed()`, before adding any details. It checks that every
edge joins exactly two faces with matching winding.

### 5. Add the details

There are two safe ways to attach a detail:

- **Decals** for lamps, grille, plate, stripes and pillars. Calculate their
  corners from the panel beneath and lift them .006 to .008 along its normal.
- **Seated parts** for the wing, mirrors and exhausts. Push one end slightly
  into the shell and leave out the hidden face to save triangles.

Let lamps wrap around the bumper corner, and follow every bend in the bonnet
with the stripe. Small touches like these tie the details to the body.

## Texturing a custom car

For a **repaint**, edit the [main sheet](../../assets/vehicles/dethrace_gt_hd.png)
or the [detail sheet](../../assets/vehicles/dethrace_gt_panels.png)
and keep each panel in its current rectangle. Skip to [Checking the result](#checking-the-result)
to rebuild both versions. For a **new shape or atlas layout**, update
`panel_uv` in the [builder](../../tools/build_dethrace_gt.py) as well.
The builder recreates the Blender scene on every run, so UV edits made only
in the generated `.blend` will be lost.

### 1. Lay out the artwork

An atlas is one image containing several panel textures. Use an opaque sRGB
PNG for the base colour. Test Drive samples RGB and ignores transparency.
Leave a few pixels of matching colour around each panel so that sampling near
its edges does not pick up a neighbouring panel.

| Main sheet region | Artwork | Local axes for mapping |
| --- | --- | --- |
| Top left | Door, handle and sill | Z along the car, Y up |
| Top right | Bonnet vents and stripe | X across the car, Z along it |
| Bottom left, upper half | Front bumper, grille and headlights | X across, Y up |
| Bottom left, lower half | Rear bumper, tail lamps and plate | X across, Y up |
| Bottom right | Tyre sidewall and rim | Z and Y relative to the hub |

The detail sheet has the roof at top left, boot at top right and barred
glass at bottom left. The lower right contains four horizontal strips for
fenders, hazard markings, brushed steel and dark trim. Keep both sheets
the same size. The builder packs them side by side without resampling.

The GT reuses the door artwork on both sides. Check both sides if you add
lettering. Give the opposite door its own crop if the lettering reads backwards
and reversing the whole image would move the handle to the wrong end.

### 2. Map a panel

`panel_uv(key, points)` receives a material name and three local positions.
Return one `(u, v)` pair per corner **in the same order**. The GT tries `original_uv` first. Returning
`None` there delegates to `detail_uv`. Both use sheet-local coordinates.
`panel_uv` halves U and adds .5 for the detail sheet. All 468 GT triangles
must have nonzero UV area. U increases to the right and V down from the top left.
Divide pixel X by image width and pixel Y by image height to get UVs.
Keep both coordinates strictly between 0 and 1. Test Drive treats a zero U
on the first corner as an untextured triangle.

For example, the GT door uses this branch inside `original_uv`:

```python
if key == "Paint" and all(abs(x) > .82 and abs(z) <= 1.13 for x, y, z in points):
    return [(.25 + .214 * z, .01 + .43 * (.83 - y) / .53) for x, y, z in points]
```

The test selects painted triangles on the outer flanks between the arches.
The door centre at Z = 0 lands at U = .25 on the main sheet and .125 in
the packed atlas. The top at Y = .83 maps to
V = .01 and the sill at Y = .30 maps to V = .44. For a different door,
adjust both the selection and the mapping. Use the same bounds for every
triangle in the panel so shared corners line up. Scaling each triangle to
fill the crop repeats the artwork across the panel.

`MeshBuilder.mapped_faces()` supplies both exports. The builder writes
`(u, 1 - v)` to Blender's face corners and `(u, v)` to the C header.
Keep the V flip in the Blender assignment only.

### 3. Connect the material

For an existing textured material such as `Paint`, the UV rule is enough.
For a new material, add its colour, role, metallic value and roughness to
`MATERIALS`. The loop in `main()` creates each `_HD` material, connects
the atlas to **Base Color** and stores the flat colour in `fallback`.

Use `COLOUR` for fixed colours. The GT's `PAINT` role lets Test Drive tint
amber pixels for rivals. If your paint changes hue, check the colour test in
[`SampleAtlas`](../../src/DETHRACE/circuit/view.c). Keep brake lamps on
separate `TAIL_LAMP` faces so braking lights up only the lamps.

## Exporting the GLB

- Wind every face outwards. The builder takes an outward hint for each face and
  flips it when needed.
- Enable backface culling on the materials, so the GLB is single-sided and
  winding mistakes are visible.
- Share vertices within a part, and share one mesh between wheels on the same
  side.
- Export the vehicle with UVs and the embedded atlas. Exclude studio objects and animation.
- Keep `export_texcoords` and `export_extras` enabled for the UVs and fallback colours.

## Checking the result

Run these commands from the repository root with CMake already configured
in `build`. Install Pillow in the viewer's Python environment
(`python -m pip install Pillow`) to display the embedded PNG and run the UV test.

```sh
blender --background --python tools/build_dethrace_gt.py
python -m unittest tests.test_model_viewer
cmake --build build --config Release --target dethrace_gt_car_test dethrace dethrace_launcher
ctest --test-dir build -C Release -R gt_car
```

The Blender command regenerates the scene, GLB, C header, BMP and preview.
The Model Viewer reads the PNG embedded in the GLB. Test Drive uses the
compiled UVs and loads `dethrace_gt_hd.bmp` beside the executable. Build
`dethrace_launcher` after a repaint to copy both runtime assets.

The tests check UVs across the two exports, nonzero UV area on every face,
the RGB pixels of both embedded sheets, BMP dimensions, model size, triangle
counts, wheel clearance and winding. Also check the artwork in both renderers:

- Toggle **HD** in the Model Viewer to compare against the flat colours.
  Look for mirrored text, seams across triangles and stripes that jump at panel edges.
- View it from the front, rear, side, both three-quarter angles, low down and
  underneath. A single flattering render hid the first GT's faults.
- Turn backface culling on. Missing panels mean flipped faces.
- Check it in Test Drive's chase view, where the rear matters most and small
  details shrink to a few pixels.

## Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| HD is disabled for the GT | Viewer cannot decode the embedded PNG | Check Pillow in the launcher's Python environment and rebuild the GLB |
| Viewer shows new paint but Test Drive looks flat or stale | Missing or old BMP beside the executable | Rebuild `dethrace_launcher` and check the output directory |
| Artwork is upside down | V flipped twice or missing a flip | Return top-left UVs from `panel_uv` and flip V once for Blender |
| A panel stays flat in both views | Its triangles missed the UV rule | Check the material name and all three local positions against the selection |
| Bumper or splitter floats | Separate box beside a curved body | Make it a band of the shell |
| Tyre cuts through the body | No wheel well, or no room to steer | Shape the arch around the moving wheel |
| Panel vanishes in another engine | Flipped winding | Fix the outward hint; keep culling on |
| Stripe or lamp flickers or sinks | Decal does not follow its panel | Derive its corners from the panel and lift it |
| Gap under the windows | Cabin has its own base points | Start it from the deck edge |
| `Degenerate ... triangle` error | Three points lie on one line | Split the panel with `fan` or `strip` |
| `open or flipped edges` error | Neighbours use different edge points | Reuse the same points on both sides |

## Starting another car

Copy the build script and change the output names, then work in this order:
ring tables, belt and deck lines, cabin, details. Changing those few numbers is
enough to turn the coupe into a wedge, a saloon or a truck-like shape.

The game and tests currently expect one bundled car. Another one also needs its
own header names, a `CarBody` option and drawing code in Test Drive, a Model
Viewer entry, and tests with its own triangle counts. For a separate atlas,
update the PNG input and BMP output in the copied builder, load the matching
BMP in Test Drive, and include the new GLB and BMP in the
[CMake copy and install rules](../../src/DETHRACE/CMakeLists.txt).
