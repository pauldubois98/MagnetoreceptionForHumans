# Building a laser-cut case

This tutorial is for the two wooden cases: the one for the [Nano](../nano/README.md) and the one for the [ATmega328P](../atmega328p/README.md). They are built the same way. Where they differ, the step says so.

In the pictures, the parts added at each step are orange. They show the 2.5 mm version; the 3.75 mm one goes together in the same way.

The steps were checked on a 3D model, but not yet with real wood. **Try each step without glue first.**

## What you need

- A sheet of plywood, 2.5 or 3.75 mm thick:

  | Case | 2.5 mm wood | 3.75 mm wood |
  |---|---|---|
  | Nano | 293 × 156 mm | 300 × 170 mm |
  | ATmega328P | 298 × 154 mm | 299 × 161 mm |

- Wood glue, a damp cloth, fine sandpaper, and masking tape or rubber bands to hold the box while it dries
- For the Bluetooth switch, glue or two M2 screws with nuts, in **nylon or brass**
- Double-sided tape or foam, to hold the battery

Do not use steel screws or nails, or leave a magnet in the box: they disturb the compass.

## Parts

| Part | How many | What it does |
|---|---|---|
| Floor, lid | 1 of each | |
| Left wall | 1 | has the USB openings |
| Right wall | 1 | has an opening for the Bluetooth switch on the ATmega328P, none on the Nano |
| Battery end | 1 | short wall without small slots |
| Sensor end | 1 | the other short wall, with two small slots on the Nano |
| Divider | 1 | separates the battery from the board |
| Rib | 2 | carry the board |
| Lip | 2 | hook over the top edge of the board |
| Stop | 2, Nano only | hold the other edge of the board |
| Motor cradle | 2, ATmega328P only | hold the motor |
| Post | 1 | under the lid, keeps the board down |
| Key | 2 | lock the lid |
| Belt bridge, belt spacers | 1 and 4 | make the belt loop |

The parts are named in the picture for the [Nano](../nano/laser_preview.png) and for the [ATmega328P](../atmega328p/laser_preview.png). On the ATmega328P, the two short walls are identical.

## 1. Cut the parts

1. Measure the real thickness of the wood in a few places. If it is not 2.5 or 3.75 mm, [make a drawing for your wood](#if-the-joints-do-not-fit).
2. Open the `laser_….svg` file of your version. Check that its size is the one in the table above, so that nothing was rescaled.
3. First cut only the divider and the two lips, and push the lips into the divider. They should go in by hand and stay in place.
4. Cut everything else: the red lines (holes) first, then the blue ones (outlines).
5. Sort the small parts at once, because they look alike. Sand off the burnt edges lightly: too much makes the joints loose.

## 2. Glue the lips into the divider

![The two lips go into the slots of the divider](1_lips.png)

Push the tab of each lip into its slot in the divider: one slot is at the left end, the other is a hole near the right end. The lips must be square to the divider, with their hooks at the top, pointing away from it.

**Do this before gluing the divider to the floor.** Afterwards, the rib is in the way.

## 3. Glue the ribs and the divider to the floor

![The ribs, then the divider, go down into the floor](2_floor.png)

1. Put the floor down with the pair of slots that are close together away from you.
2. Glue the two ribs into the slots, with their **taller ends on the right**.
3. Lower the divider into the last slots, with the lips towards you. Their hooks pass above the first rib.

- **Nano:** both ribs stand in closed slots.
- **ATmega328P:** the second rib is at the very edge of the floor, and the sensor end will be glued against it. Wipe away any glue that comes out on the outside. Then glue the two motor cradles into the two slots near the first rib, on the right, with their notches up. Their sides are thin: push on the middle.

## 4. Glue the two side walls

![The left and right walls slide in from the sides](3_side_walls.png)

Push the walls in from the sides, with the four hooks at the top, pointing towards you. The wall with the USB openings goes on the left. The ends of the divider go into the small slots of the walls.

Go on to the next step before the glue sets, so that you can still square the box.

## 5. Glue the two ends

![The battery end and the sensor end close the box](4_ends.png)

1. **Nano only:** glue the two stops into the slots of the sensor end, pointing into the box. They must rest flat on the floor: if one does not, turn it over. There are none on the ATmega328P.
2. Push the battery end in beside the divider, and the sensor end at the other side.
3. Check that the box is square: both diagonals must be the same length.
4. Hold it with tape or rubber bands, wipe off the extra glue, and let it dry.

Keep glue away from the hooks: the lid slides under them.

## 6. Glue the post under the lid

![The post goes into the small square hole of the lid](5_lid.png)

Glue the post into the small hole near the left edge of the lid. Before gluing, put the lid on the box to see which side is the underside: with the ventilation slots towards the sensor end, the hole must be on the left, by the USB openings.

Leave the two keys loose.

## 7. Glue the belt loop

![Two piles of spacers and the bridge, under the floor](6_belt_loop.png)

1. Glue the four spacers into two piles of two.
2. Glue the piles under the middle of the floor, 44 mm apart, then the bridge across them.

The belt passes between the two piles. The loop takes a belt up to 44 mm wide and 5 mm thick: if yours is thicker, add a spacer to each pile.

Let all the glue dry completely, overnight if you can, before putting the electronics in.

## 8. Put the electronics in

Before you start, check that the board works, unplug the battery, and cover the pins of the switch with tape or heat-shrink tube.

### Nano

![The Nano board, battery and switch in the box](7_inside_nano.png)

1. Put the battery in its compartment with double-sided tape or foam. Pass its wires over the low part of the divider, on the right.
2. Push the Bluetooth switch into the left wall from the inside, above the battery. Hold it with glue or two screws.
3. Tilt the board, slide its top edge (the Bluetooth module side) under the two lips, then lower the other end between the lips and the stops.

### ATmega328P

![The ATmega328P board, battery, motor and switch in the box](7_inside_atmega328p.png)

1. Put the battery in its compartment with double-sided tape or foam. Pass its wires through the gap in the divider.
2. Push the Bluetooth switch into the right wall from the inside. Hold it with glue or two screws.
3. Lay the motor in the notches of its two cradles, with its wires towards the battery and its weight sticking out on the other side. Hold it with a little hot glue or double-sided tape, and keep the glue away from the weight. Run the motor: the weight must touch nothing.
4. Tilt the board, slide its top edge (the Bluetooth module side) under the two lips, then lower the other end. The battery wires pass under the Bluetooth module.

### Both

- Check that no wire is pinched under the board, and that none can touch the motor.
- Try the USB cable in each opening.
- Plug the battery in. Check the + and − of the plug first: they are not the same on all batteries.

## 9. Close the box

![Put the lid down, slide it, then lock it with the keys](8_close.png)

1. Put the lid on, about 6.5 mm too far towards the sensor end, so that its notches go around the hooks.
2. Slide it towards the battery end, until it is level with the walls.
3. Push a key into the gap beside each of the two hooks at the battery end. If the keys are loose, hold them with a piece of tape.

To open it, take the keys out and slide the lid back.

Finally, put the box on your belt, [open the compass page](https://pauldubois98.github.io/MagnetoreceptionForHumans/), calibrate the sensor and set the direction of the box.

## If the joints do not fit

Make a new drawing, from the project folder. You need [uv](https://docs.astral.sh/uv/).

```sh
uv run --group case case/scripts/laser.py --board nano --thickness 2.7 --kerf 0.15
```

- `--board` is `nano` or `atmega328p`.
- `--thickness` is the thickness that you measured, from 2 to 4.4 mm.
- `--kerf` is the width that the laser burns away. Increase it if the joints are loose, reduce it if they are too tight.
- `--sheet` is the width of the wood, 300 mm if you leave it out.
