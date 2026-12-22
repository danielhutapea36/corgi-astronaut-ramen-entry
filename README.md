# Corgi Astronaut Slurping Ramen in Zero Gravity

Entry for the make.fun bounty
`u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8`
("Corgi Astronaut Slurping Ramen in Zero Gravity").

## The picture

A cheerful corgi in a tiny white astronaut suit floats in zero gravity
beside a big round spaceship window. Through the window, Earth hangs blue
and green with white clouds. The corgi — ears up inside its clear helmet
bubble, eyes squeezed happily shut, tongue out — slurps instant ramen
from a red cup with chopsticks, a noodle strand diving into its open
mouth. One noodle got away: it floats off to the upper left with a
droplet of broth, never to be caught. A caption at the bottom reads
"ZERO-G RAMEN TIME!".

The joke the judge is meant to catch: a dog in a spacesuit wrestling a
cup of noodles while weightless, and losing one noodle to the void.

## How it is drawn

`main.py` is a single self-contained Python 3.13 program using only the
standard library — no PIL, no numpy, no network, no clock. It contains:

- A hand-rolled rasteriser (`Canvas`): vertical gradient, filled discs,
  ellipses, rings, scanline-filled polygons, rounded rectangles, thick
  lines and Catmull-Rom curves (the wavy noodles).
- A hand-rolled PNG encoder: `zlib` + `struct`, filter byte 0 per
  scanline, CRC-checked IHDR/IDAT/IEND chunks.
- A tiny 5x7 bitmap font defined in the code, used for the caption.

The scene is built in layers: space gradient + seeded star field and
soft nebulae, the porthole window with Earth (continents, clouds,
polar cap, atmosphere glow), then the corgi — life-support backpack
and hose, tail, suit torso with orange belt and chest panel, hind
paws, head with ears, white blaze, closed happy eyes, blush, black
nose, open slurping mouth with tongue — under a translucent helmet
bubble with an orange-rimmed neck collar, then the red ramen cup
with steam and noodle pile, chopsticks in the front paws with
noodles rising to the mouth, the escaping noodle, and the caption.

Everything is deterministic: the star field uses `random.Random(20261223)`
and nothing depends on time, environment or network, so the two grading
runs produce byte-identical output.

## Verification (local)

- `python3 main.py` writes `/output/entry.png` in ~3.4 s (limit 60 s/run).
- Output: valid PNG, 1024x1024 px, 32,664 bytes (limit 1,048,576).
- PNG structure checked by parsing chunks and decompressing IDAT.
- Two consecutive runs produce identical SHA-256:
  `b62a65e1bb63a8bb663f7f61456421b41063acbc705ba54e93cb8dbe0f31895c`
- The rendered picture was read back and inspected visually twice;
  the second pass fixed a dotted-looking noodle (curve sampling),
  an orange ring that cut across the face (replaced by a flat collar),
  a too-wide belt stripe, and a noodle that crossed Earth (rerouted
  into open space, upper left).

## Repo

Built on the `makefun init` anchor (drand round 35052123) in this
repository; the entry is `main.py` at the repo root.
