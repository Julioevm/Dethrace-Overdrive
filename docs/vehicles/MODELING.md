# Modelling low-poly vehicles

How the [Dethrace GT](../../assets/vehicles/README.md) was made, written as a
recipe for the next car. The working example is
[`tools/build_dethrace_gt.py`](../../tools/build_dethrace_gt.py).

## The main idea

**Build the car as one closed shell, then add details to it.** Bumpers, lips,
wheel wells and the cabin are bands of the same surface and share their edges.
They are not boxes placed near the body. Separate boxes were what made the
first GT look wrong: its splitter floated below the nose, and its flanks ran
straight through the tyres.

The style comes from a few choices:

- Large flat facets with flat shading. No textures or smoothing.
- One plain colour per material, with dark trim separating painted areas.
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

## Exporting the GLB

- Wind every face outwards. The builder takes an outward hint for each face and
  flips it when needed.
- Enable backface culling on the materials, so the GLB is single-sided and
  winding mistakes are visible.
- Share vertices within a part, and share one mesh between wheels on the same
  side.
- Export only the vehicle, without studio objects, UVs or animation.
- Generate the GLB, `.blend` and C header from the same mesh data. Edit the
  script, not the generated files; manual `.blend` edits are lost on rebuild.

## Checking the result

```sh
blender --background --python tools/build_dethrace_gt.py
python -m unittest tests.test_model_viewer
cmake --build build --config Release --target dethrace_gt_car_test dethrace dethrace_launcher
ctest --test-dir build -C Release -R gt_car
```

The tests cover size, triangle counts, wheel clearance and outward-facing
surfaces. They cannot judge the design, so also look at the exported GLB:

- View it from the front, rear, side, both three-quarter angles, low down and
  underneath. A single flattering render hid the first GT's faults.
- Turn backface culling on. Missing panels mean flipped faces.
- Check it in Test Drive's chase view, where the rear matters most and small
  details shrink to a few pixels.

## Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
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
Viewer entry, and tests with its own triangle counts.
