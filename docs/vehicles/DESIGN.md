# Designing a combat car

Start with a recognisable vehicle and decide **which part the driver wants
to hit you with**. Give that part the strongest shape on the car. Then show
how the rest of the vehicle has been changed to take the punishment.

Use this guide when sketching a car. The [modelling guide](MODELING.md)
covers building the shell, mapping textures and exporting to the game.

## What to look for in the original cars

These observations come from front and rear three-quarter views of the
Carmageddon models with the local HD textures enabled. To inspect them,
select Carmageddon in the launcher, open **Extras → Model Viewer** and
look for the file names below. Turn HD off to see how much of the design
survives with the original textures.

| Model | What stands out | What to borrow for a new design |
| --- | --- | --- |
| `OTIS` | A row of short points under a wide chrome bumper. The red body, bright side trim and tall tail fins still dominate the profile. | Extend an existing trim line into a weapon. On a distinctive donor car, a small change can be enough. |
| `DUMP` | A broad curved plough fills the front view. Yellow bodywork, striped edges and a compact white cab remain visible from behind. | Let one oversized tool establish the vehicle's job. Repeat its colours and markings at the rear. |
| `HAMMER` | Two armoured wheel housings end in paired points. A low recessed centre separates them. A red stripe runs back to a heavy studded tail. | Use the gaps between heavy shapes to make their thickness visible. Carry the reinforcement around to the back. |
| `EAGBLUE` | A dark serrated spine rises over a low blue body and remains visible above the rear deck. | Put a blade along the main curve of a fast car. Keep the flanks clear so the low stance survives. |
| `PITBULL` | A barred nose and a tall towing boom bracket a yellow work truck. The hook, door number and striped rear step tell the same story. | Use equipment that belongs to the donor. A familiar tool can give the car a more distinctive outline than another set of spikes. |
| `HARRY` | A tubular guard frames the grille above a row of painted teeth. The side and rear are comparatively plain. | Combine a simple piece of geometry with a bold graphic. The paint can suggest far more teeth than the mesh needs. |
| `IVAN` | A square saloon sits high above four huge tyres. The exposed space below the body is visible head-on and from behind. | Try changing stance and wheel proportions before adding armour. The wheels themselves can make a car look dangerous. |

These are visual references. The shapes alone tell us nothing about the
cars' collision or damage behaviour.

## Sketch the car in three passes

### 1. Pick a donor and a favourite collision

Write a one-line brief. For example, *a bank courier van whose driver backs
through roadblocks*. Sketch the stock van first. Keep two features that
identify it, such as the high roof and split rear doors. Now draw the rear
as the business end, with a deep steel crossbar and guarded door hinges.
That decision also gives the player something distinctive to see in chase view.

Try two or three solid-black silhouettes before drawing bolts or paint.
Compare them at the same size. A low wedge, a tall truck and a wide saloon
should be easy to tell apart even if they all carry steel plates.

### 2. Make the hardware belong to the body

Choose one dominant feature. Use smaller parts to explain how it attaches
and which surfaces it protects.

| Feature | Shape and attachment | Detail to paint |
| --- | --- | --- |
| Reinforced bumper | Wrap a thick beam around the corners. Step it back into the wings and leave a dark gap below the grille. | Bright rubbed corners, dark seams and a few large bolt heads |
| Spikes | Seat broad roots in a common rail. Space the tips far enough apart to see daylight between them at game size. | Dark collars and bright tips |
| Blade | Give it a visible bevel and a base that follows a bonnet ridge, sill or roof line. Check it edge-on. | A continuous pale cutting edge against a darker steel face |
| Armour plate | Follow the door or arch contour. Show the thickness on one exposed edge and leave wheel travel clear. | Overlap shadows, fasteners and chips along the leading edge |
| Window guard | Frame the glass with a few broad bars. Preserve enough dark glass to locate the cabin. | Fine mesh, slots and recessed mounting plates |

Spend triangles on the outside contour, visible thickness and openings.
Paint shallow details inside those shapes. A flat spike graphic disappears
in profile. A modelled bolt that covers one pixel in chase view can usually
go into the [texture atlas](MODELING.md#texturing-a-custom-car).

### 3. Give the steel, paint and wear different jobs

- **Body colour** identifies the car in traffic. Leave a broad patch visible
  on the roof or rear quarters, even on a heavily plated car.
- **Steel** reads well as three values at game size. Use a dark mounting
  seam, a middle-grey face and a narrow bright edge. Check that the edge
  remains visible against both the road and the body.
- **Markings** connect the views. Carry a stripe over the roof, repeat a
  race number on the boot, or echo the front hazard bands on the rear step.
  Leave quiet space around the lamps.
- **Wear** records the car's favourite collision. On the courier van, polish
  the rear bar's corners, chip the paint beside the hinges and collect grime
  under the bar. Keep the upper doors clean enough to read the company logo.

## Worked example — armouring the Dethrace GT

The [GT](../../assets/vehicles/README.md) kept its gold body, cream stripe,
raised wing and **468 triangles**. All 40 entries in the local Carmageddon
Model Viewer catalogue, including colour variants, use fewer triangles.
The assembled models range from 194 to 422 triangles. Compare `HAMMER` (240)
and `HARRY` (310) for two ways to suggest a heavy front.

![Rear view of the GT with barred glass, vented boot and striped wing](gt_rear.png)

The first pass used the [main sheet](../../assets/vehicles/dethrace_gt_hd.png).
A bright upper edge and a dark seam give the steel bumper caps depth.
Scrapes along the bolted door strip suggest sideswipes. In chase view,
most of that work disappears behind the car.

The second pass mapped the [detail sheet](../../assets/vehicles/dethrace_gt_panels.png)
onto the remaining faces. The roof plates frame the cream stripe, vertical
bars break up the rear glass and diagonal hazard bands pick out the wing.
Check the [Test Drive view](test_drive.png) to see which shapes still read
at driving distance. The bars and vents are painted onto the existing panels.

Paint can suggest thickness within a panel. Only change the mesh if the
design needs a different outline or a visible opening, such as daylight
between projecting teeth. Try reallocating existing faces first.

## Review before export

- **Front:** Can another player tell which part is meant to hit them?
- **Side:** Is the donor recognisable? Do the attachments look seated when
  viewed low down and with the wheels turned?
- **Rear:** Can you identify the car in a pack and see when it brakes?
- **At game size:** Do the gaps between points, the bright steel edges and
  the main marking survive? Remove or simplify details that turn into noise.
- **In motion:** Check wheel clearance, flickering overlays and rival paint
  colours in Test Drive. Run the [model checks](MODELING.md#checking-the-result).
