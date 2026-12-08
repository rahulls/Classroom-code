"""The Slow Change: suggest up to 3 objects to change in each of Rahul's pictures (games/slow/pictures/easy|hard).

Flat cartoon pictures are made of solid colour areas. The picture is reduced to a small palette, split into connected
areas of one colour, and each area is scored: colourful (not grey, not skin, not sky), solid (fills its box), not on the
edge of the picture, and the right size (big for easy pictures, small for hard ones). The best 3, spread apart and of
different colours, are then cut out properly at full size (hue-based, stopping at edges, kept inside their box).

    python slow_candidates.py <pictures_dir> <out_dir> [names...]

Writes <out_dir>/<group>/<name>.json (the 3 picks: seeds, box, tolerances, target hue), mask_<i>.png and a
preview.jpg per picture, plus sheet_<group>.jpg to check them all by eye.
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).parent))


def grow(m, n=1):
    for _ in range(n):
        d = m.copy()
        d[1:] |= m[:-1]; d[:-1] |= m[1:]; d[:, 1:] |= m[:, :-1]; d[:, :-1] |= m[:, 1:]
        m = d
    return m


def shrink(m, n=1):
    return ~grow(~m, n)


def components(lbl):
    """Connected areas of equal palette index (4-neighbour), by min-label propagation with pointer jumping."""
    H, W = lbl.shape
    ids = np.arange(H * W, dtype=np.int64).reshape(H, W)
    same_r = np.zeros((H, W), bool); same_r[:, :-1] = lbl[:, :-1] == lbl[:, 1:]
    same_d = np.zeros((H, W), bool); same_d[:-1] = lbl[:-1] == lbl[1:]
    for _ in range(2000):
        old = ids
        n = ids.copy()
        r = np.where(same_r[:, :-1], np.minimum(ids[:, :-1], ids[:, 1:]), ids[:, :-1])
        n[:, :-1] = np.minimum(n[:, :-1], r); n[:, 1:] = np.where(same_r[:, :-1], np.minimum(n[:, 1:], r), n[:, 1:])
        d = np.where(same_d[:-1], np.minimum(n[:-1], n[1:]), n[:-1])
        n[:-1] = np.minimum(n[:-1], d); n[1:] = np.where(same_d[:-1], np.minimum(n[1:], d), n[1:])
        flat = n.ravel()
        flat = flat[flat]                                   # pointer jumping
        ids = flat.reshape(H, W)
        if np.array_equal(ids, old):
            break
    return ids


def edges(rgb, blur=2.0):
    a = np.asarray(Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(blur)), np.float32)
    gx = np.abs(np.diff(a, axis=1, append=a[:, -1:])).max(-1)
    gy = np.abs(np.diff(a, axis=0, append=a[-1:])).max(-1)
    return np.maximum(gx, gy)


def cut(rgb, hsv, seeds, box, htol=10, smin=60, vmin=40, gmax=26, close=3):
    """The object at full size: pixels connected to the seeds with a similar hue, colourful enough, not across a
    strong edge, inside the box."""
    h, s, v = (hsv[..., i].astype(np.int32) for i in range(3))
    g = edges(rgb)
    bm = np.zeros(h.shape, bool)
    bm[box[1]:box[3], box[0]:box[2]] = True
    out = np.zeros(h.shape, bool)
    for sx, sy in seeds:
        h0 = h[sy, sx]
        dh = np.minimum(np.abs(h - h0), 256 - np.abs(h - h0))
        ok = (dh <= htol) & (s >= smin) & (v >= vmin) & (g < gmax) & bm
        ok[sy, sx] = True
        m = np.zeros(h.shape, bool)
        m[sy, sx] = True
        prev = 0
        for _ in range(3000):
            m = grow(m, 3) & ok
            c = int(m.sum())
            if c == prev:
                break
            prev = c
        out |= m
    out = shrink(grow(out, close), close)
    return grow(out, 1) & bm


def candidates(rgb, group, want=3):
    H, W = rgb.shape[:2]
    k = 4                                                   # work on a quarter-size picture
    small = Image.fromarray(rgb).resize((W // k, H // k), Image.BOX)
    pal = small.quantize(colors=24 if group == "easy" else 40, method=Image.Quantize.MEDIANCUT)
    lbl = np.asarray(pal)
    ids = components(lbl)
    sh = np.asarray(small.convert("HSV")).astype(np.int32)
    total = lbl.size
    lo, hi = ((0.0025, 0.08) if group == "easy" else (0.0012, 0.012))
    easy = group == "easy"
    uniq, counts = np.unique(ids, return_counts=True)
    out = []
    for u, c in zip(uniq, counts):
        frac = c / total
        if not lo <= frac <= hi:
            continue
        ys, xs = np.nonzero(ids == u)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        fill = c / ((x1 - x0) * (y1 - y0))
        if fill < (0.28 if easy else 0.35) or x0 == 0 or y0 == 0 or x1 >= W // k or y1 >= H // k:
            continue
        hh, ss, vv = sh[ys, xs, 0], sh[ys, xs, 1], sh[ys, xs, 2]
        hue, sat, val = float(np.median(hh)), float(np.median(ss)), float(np.median(vv))
        if sat < (70 if easy else 90) or val < 50:
            continue                                        # greys, whites, dark things
        if 5 <= hue <= 28 and sat < 170:
            continue                                        # skin and wood tones
        if 130 <= hue <= 160 and y0 < (H // k) * 0.35 and sat < 150:
            continue                                        # sky
        # how different it is from what is around it
        m = ids == u
        ring = grow(m, 3) & ~m
        rh = sh[ring][:, 0] if ring.any() else hh
        dh = np.minimum(np.abs(rh - hue), 256 - np.abs(rh - hue))
        contrast = float(np.mean(dh > 14))
        if contrast < (0.42 if easy else 0.55):
            continue
        aspect = max(x1 - x0, y1 - y0) / max(1, min(x1 - x0, y1 - y0))
        score = contrast * 2 + fill + sat / 255 - (0.3 if aspect > 4 else 0) + (frac / hi)
        cy, cx = np.median(ys), np.median(xs)
        # the seed: a pixel of the area nearest its middle
        d2 = (ys - cy) ** 2 + (xs - cx) ** 2
        j = int(np.argmin(d2))
        out.append(dict(score=score, hue=hue, seed=(int(xs[j] * k + k // 2), int(ys[j] * k + k // 2)),
                        box=(int(max(0, x0 * k - 12)), int(max(0, y0 * k - 12)), int(min(W, x1 * k + 12)), int(min(H, y1 * k + 12))),
                        frac=frac))
    out.sort(key=lambda o: -o["score"])
    picks = []
    for o in out:
        bx = o["box"]
        far = all(bx[2] < p["box"][0] or bx[0] > p["box"][2] or bx[3] < p["box"][1] or bx[1] > p["box"][3] for p in picks)
        hue_new = want > 3 or all(min(abs(o["hue"] - p["hue"]), 256 - abs(o["hue"] - p["hue"])) > 10 for p in picks)
        if far and hue_new:
            picks.append(o)
        if len(picks) == want:
            break
    return picks


TARGET = [150, 200, 110]          # how far each pick's colour turns (degrees), different for the three


def main(pics_dir, out_dir, only=()):
    pics_dir, out_dir = pathlib.Path(pics_dir), pathlib.Path(out_dir)
    f = ImageFont.truetype("arialbd.ttf", 30)
    for group in ("easy", "hard"):
        files = sorted(p for p in (pics_dir / group).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        tiles = []
        for p in files:
            if only and p.stem not in only:
                continue
            im = Image.open(p).convert("RGB")
            rgb, hsv = np.asarray(im), np.asarray(im.convert("HSV"))
            picks = candidates(rgb, group, want=8)
            od = out_dir / group / p.stem
            od.mkdir(parents=True, exist_ok=True)
            ov = im.convert("RGBA")
            after = im.copy()
            specs = []
            for i, o in enumerate(picks):
                m = cut(rgb, hsv, [o["seed"]], o["box"])
                if m.sum() < 400:
                    continue
                Image.fromarray((m * 255).astype(np.uint8)).save(od / f"mask_{len(specs)}.png")
                col = [(255, 40, 70), (30, 200, 255), (255, 210, 30), (80, 255, 90), (255, 120, 255), (255, 150, 40), (160, 120, 255), (255, 255, 255)][len(specs)]
                edge = grow(m, 4) & ~m
                lay = Image.new("RGBA", im.size, col + (0,))
                lay.putalpha(Image.fromarray((edge * 255).astype(np.uint8)))
                ov.alpha_composite(lay)
                ys, xs = np.nonzero(m)
                ImageDraw.Draw(ov).text((int(xs.min()), int(ys.min()) - 34), str(len(specs) + 1), font=f, fill=col, stroke_width=4, stroke_fill=(0, 0, 0))
                deg = TARGET[len(specs) % 3]
                hs = np.asarray(after.convert("HSV")).copy()
                hs[..., 0] = np.where(m, (hs[..., 0].astype(int) + int(deg / 360 * 255)) % 256, hs[..., 0])
                after = Image.composite(Image.fromarray(hs, "HSV").convert("RGB"), after, Image.fromarray((m * 255).astype(np.uint8)))
                specs.append(dict(seeds=[list(o["seed"])], box=list(o["box"]), hue=deg, area=round(float(m.mean()) * 100, 2)))
            (od / "picks.json").write_text(json.dumps(dict(picture=p.name, group=group, picks=specs), indent=1), encoding="utf-8")
            prev = Image.new("RGB", (1680, 472), "white")
            prev.paste(ov.convert("RGB").resize((840, 472)), (0, 0))
            prev.paste(after.resize((840, 472)), (840, 0))
            prev.save(od / "preview.jpg", quality=82)
            tiles.append((p.stem, prev, len(specs)))
            print(group, p.stem, len(specs), [s["area"] for s in specs], flush=True)
        if tiles and not only:
            fs = ImageFont.truetype("arialbd.ttf", 20)
            sheet = Image.new("RGB", (1680 // 2 * 2, len(tiles) * 262 + 10), "white")
            for i, (name, prev, n) in enumerate(tiles):
                sheet.paste(prev.resize((840, 236)), (0, i * 262 + 22))
                ImageDraw.Draw(sheet).text((6, i * 262 + 2), f"{group.upper()} {i + 1}: {name} ({n} picks)", font=fs, fill="black")
            sheet.save(out_dir / f"sheet_{group}.jpg", quality=80)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], tuple(sys.argv[3:]))
