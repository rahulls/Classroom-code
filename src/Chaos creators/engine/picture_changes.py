"""The Slow Change from a picture (Rahul, 8 Dec: "can you extract objects from a scene I give and change their colour or
shape? Positioning won't change."). Flat illustrations are made of clean colour areas, so an object is picked by
seed points: every pixel connected to a seed whose colour stays close to the seed's colour (plus a 2-pixel edge).

    python picture_changes.py <picture> <out_dir> <spec.json>

spec.json: [{"name": "awning", "seeds": [[x, y], ...], "tol": 40, "type": "colour" | "fade", "hue": 150}, ...]
(points in the picture's own pixels). Writes for each change i: mask_i.png (white = the object) and after_i.png (the
picture with the change fully done: recoloured, or the object removed and its hole filled from the surroundings),
plus preview.jpg to check them by eye.
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _grow(m):
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    d[:, 1:] |= m[:, :-1]
    d[:, :-1] |= m[:, 1:]
    return d


def region(a, seeds, tol=40, edge=2):
    H, W = a.shape[:2]
    out = np.zeros((H, W), bool)
    for sx, sy in seeds:
        ref = a[sy, sx]
        sim = np.sqrt(((a - ref) ** 2).sum(-1)) < tol
        m = np.zeros((H, W), bool)
        m[sy, sx] = True
        while True:
            d = _grow(m) & sim
            if (d == m).all():
                break
            m = d
        out |= m
    for _ in range(edge):
        out = _grow(out)
    return out


def hue_shift(a, mask, deg):
    hsv = np.asarray(Image.fromarray(a.astype(np.uint8)).convert("HSV")).copy()
    hsv[..., 0] = np.where(mask, (hsv[..., 0].astype(int) + int(round(deg / 360 * 255))) % 256, hsv[..., 0])
    return np.asarray(Image.fromarray(hsv, "HSV").convert("RGB"), np.float32)


def fill_hole(a, mask, iters=2000):
    """Fill the masked pixels from their surroundings (diffusion, outside in) - good for flat backgrounds."""
    H, W = mask.shape
    out = a.copy()
    known = ~mask
    todo = mask.copy()
    for _ in range(iters):
        s = np.zeros_like(out)
        n = np.zeros((H, W, 1), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            s += np.roll(np.roll(out * known[..., None], dy, 0), dx, 1)
            n += np.roll(np.roll(known, dy, 0), dx, 1)[..., None]
        newly = todo & (n[..., 0] > 0)
        out[newly] = (s / np.maximum(n, 1))[newly]
        known |= newly
        todo &= ~newly
        if not todo.any():
            break
    return out


def main(pic, out_dir, spec_path):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    a = np.asarray(Image.open(pic).convert("RGB"), np.float32)
    specs = json.loads(pathlib.Path(spec_path).read_text(encoding="utf-8"))
    tiles = []
    for i, sp in enumerate(specs):
        m = region(a, sp["seeds"], sp.get("tol", 40), sp.get("edge", 2))
        after = hue_shift(a, m, sp.get("hue", 150)) if sp["type"] == "colour" else fill_hole(a, m)
        Image.fromarray((m * 255).astype(np.uint8)).save(out_dir / f"mask_{i}.png")
        Image.fromarray(after.clip(0, 255).astype(np.uint8)).save(out_dir / f"after_{i}.png")
        ov = Image.fromarray(a.astype(np.uint8)).convert("RGBA")
        red = Image.new("RGBA", ov.size, (255, 0, 0, 0))
        red.putalpha(Image.fromarray((m * 150).astype(np.uint8)))
        ov.alpha_composite(red)
        tiles += [ov.convert("RGB"), Image.fromarray(after.clip(0, 255).astype(np.uint8))]
        ys, xs = np.nonzero(m)
        print(f"{i} {sp['name']}: {int(m.sum())} px, box {xs.min()},{ys.min()}-{xs.max()},{ys.max()}")
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 2, h * len(specs)), "white")
    for j, t in enumerate(tiles):
        sheet.paste(t, ((j % 2) * w, (j // 2) * h))
    sheet.save(out_dir / "preview.jpg", quality=85)


if __name__ == "__main__":
    main(*sys.argv[1:4])
