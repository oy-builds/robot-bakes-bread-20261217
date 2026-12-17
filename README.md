[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/oy-builds/robot-bakes-bread-20261217/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/oy-builds/robot-bakes-bread-20261217/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

# Robot Bakes Bread

A tiny, earnest kitchen robot — dusted in flour, chef hat knocked onto the
counter, one shoe slipping in the spill — proudly hoists a hilariously
lopsided sourdough overhead: tall proud dome on one side, the other end
sagging off the board with its pale crumb face showing. "TA-DA!"

`main.py` is a stdlib-only deterministic renderer. It rasterises the scene
from hand-placed vector-style shapes (scanline polygon/ellipse fills,
bezier outlines) on a 2x supersampled canvas, box-downsamples to
1024x1024, and writes a PNG to `/output/entry.png` (falling back to
`./entry.png`). No external assets, no network, byte-identical output
on every run.

Run it:

    python3 -P -s main.py
