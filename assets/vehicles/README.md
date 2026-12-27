# Dethrace GT

The Dethrace GT is the bundled low-poly coupe used by Test Drive and shown at
the top of the Model Viewer. It has **468 triangles**, including four
octagonal wheels (42 triangles each), and requires no original game files.

![Blender render of the Dethrace GT](../../docs/vehicles/dethrace_gt.png)

In the model viewer, the bundled car is listed first and can be inspected
without installing the original game:

![Dethrace GT in the model viewer](../../docs/vehicles/model_viewer.png)

Test Drive renders the same mesh as the player and opponents:

![Dethrace GT at the start of Test Oval](../../docs/vehicles/test_drive.png)

- `dethrace_gt.blend` — editable Blender scene, including the studio camera and
  lights used for the render above.
- `dethrace_gt.glb` — GLB with embedded atlas and UVs. The viewer enables HD
  by default with Pillow installed. Uncheck HD to compare the flat colours.
- `dethrace_gt_hd.png` and `dethrace_gt_panels.png` are the editable sheets.
  Keep their dimensions equal. Blender packs them side by side and exports
  `dethrace_gt_hd.bmp` for SDL 3.2. The launcher build copies the BMP beside
  the executable. Test Drive falls back to flat colours if it is missing.
- `../../src/DETHRACE/generated/dethrace_gt.h` — the same triangles compiled
  into Test Drive as a compact C table, with body and wheel part tags.
- `../../tools/build_dethrace_gt.py` — reproducible authoring, export and
  render script.

See [Modelling low-poly vehicles](../../docs/vehicles/MODELING.md) for the
approach behind the car and how to make another.

Rebuild every form after changing the geometry or materials:

```sh
blender --background --python tools/build_dethrace_gt.py
```

The bumpers, lips, wheel wells and cabin belong to one closed shell, and the
build stops if that shell has an open or flipped edge. Lamps, stripes and
pillars sit just above it; the wing, mirrors and exhausts are seated into it.
All faces are wound outward, so the GLB uses single-sided materials and works
with backface culling. Wheels on the same side share a mesh, and each wheel
node has its origin at the hub.

The model uses game-friendly coordinates (`+X` right, `+Y` up, `-Z` nose) and
the authored colours in sRGB. Test Drive tints the paint-role surfaces with
each car's existing colour, rotates the wheel groups about their hubs and uses
the tail-lamp role for the brake/reverse glow. The model viewer shows the
authored orange paint.
