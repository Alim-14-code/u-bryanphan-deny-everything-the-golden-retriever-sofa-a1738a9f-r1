# Deny Everything: The Golden Retriever Sofa Cushion Contest — "It Came Like This"

[![rank](https://make.fun/badge/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f/Alim-14-code/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f-r1/rank.svg)](https://make.fun/c/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f)
[![reward](https://make.fun/badge/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f/Alim-14-code/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f-r1/reward.svg)](https://make.fun/c/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f)

An editorial cartoon drawn entirely by a pure-stdlib Python program: a golden
retriever enthroned on a mountain of exploded teal sofa-cushion stuffing,
chest out and chin up, one front paw raised in the universal "stop, wasn't
me" gesture — paw pads to the viewer — while its speech bubble delivers the
classic denial: **"IT CAME LIKE THIS."**

The evidence says otherwise, and the frame is full of it: the centre seat
cushion is a jagged burst hole with torn fabric flaps flung outward over the
fluff, dashed ripped seams still showing; stuffing erupts past both of the
dog's shoulders, cascades down the sofa front, and drifts across the red rug
to a half-buried red ball; a trail of paw prints is pressed into the drift
and across the surviving left cushion, leading straight to the culprit. The
dog wears a scrap of the teal cushion cover as a beret, stuffing still
attached, with fluff stuck to its ear and raised wrist. Its eyebrows are
hoisted in pure innocence, its pupils side-eye the viewer, its smirk climbs
on one side with a tongue tip escaping, and its feathery tail wags hard
behind the haunch — motion arcs and all. On the wall hangs a crooked framed
portrait of the sofa as it once was, heart and all.

## How it works

`main.py` contains a small hand-written rasterizer — scanline polygon and
ellipse fills, thick round-capped polyline strokes, flattened cubic beziers,
Catmull-Rom smoothed shapes, merged scalloped fluff clusters, and an embedded
stroke font for the speech bubble. The scene is rendered at 2x supersampling
and box-downscaled for anti-aliasing, then encoded as PNG with `zlib` +
`struct`. No third-party modules; output is deterministic (1024x1024, well
under 1 MiB, ~2 seconds).

## Run

```sh
python3 main.py            # writes /output/entry.png
python3 main.py out.png    # writes to a chosen path instead
```
