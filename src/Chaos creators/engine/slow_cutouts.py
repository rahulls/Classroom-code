"""The Slow Change: cut out the objects chosen in games/slow/picks_<group>.json (3 per picture) and check them.

    python slow_cutouts.py <easy|hard> <sheet_dir> [E1 E2 ...]

Saves games/slow/masks/<id>_<n>.png (white = the object, full picture size) and review sheets in <sheet_dir>: each
picture with its 3 objects outlined and numbered, the cut-outs on a checkerboard, and the picture with all 3 changed.
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from slow_candidates import cut, grow  # noqa: E402

GAMES = pathlib.Path(__file__).resolve().parent.parent / "games" / "slow"
COLS = [(255, 40, 70), (30, 200, 255), (255, 210, 30)]


def snap(hsv, x, y, vmin=40, hint=None, rad=40):
    """Move a point that landed on an outline or a highlight to the most colourful pixel nearby (optionally of the
    hue named in "hint", in degrees: red 0, yellow 50, green 120, blue 220, purple 280, pink 330)."""
    H, W = hsv.shape[:2]
    x0, x1, y0, y1 = max(0, x - rad), min(W, x + rad + 1), max(0, y - rad), min(H, y + rad + 1)
    win = hsv[y0:y1, x0:x1].astype(np.int32)
    score = win[..., 1].copy()
    score[win[..., 2] < max(vmin, 60)] = -1
    if hint is not None:
        h0 = int(hint / 360 * 255)
        dh = np.minimum(np.abs(win[..., 0] - h0), 256 - np.abs(win[..., 0] - h0))
        score[dh > 14] = -1
    yy, xx = np.mgrid[y0:y1, x0:x1]
    score = score - 0.6 * np.hypot(xx - x, yy - y)         # prefer close by
    j = np.unravel_index(int(np.argmax(score)), score.shape)
    return int(x0 + j[1]), int(y0 + j[0])


def pick_mask(rgb, hsv, pk, size):
    W, H = size
    seeds = []
    for sx, sy in (pk.get("seeds") or [pk["seed"]]):
        h_, s_, v_ = (int(c) for c in hsv[sy, sx])
        # only a point that can't be picked (an outline, a highlight) or a point with a named colour is moved
        if pk.get("hint") is not None or s_ < pk.get("smin", 60) or v_ < pk.get("vmin", 40):
            sx, sy = snap(hsv, sx, sy, pk.get("vmin", 40), pk.get("hint"))
        seeds.append((sx, sy))
    if pk.get("box"):
        box = pk["box"]
    else:
        r = pk.get("r", 150)
        xs, ys = [s[0] for s in seeds], [s[1] for s in seeds]
        box = [max(0, min(xs) - r), max(0, min(ys) - r), min(W, max(xs) + r), min(H, max(ys) + r)]
    if pk.get("land"):
        m = land(hsv, seeds, box, pk["land"], pk.get("walls", []))
    else:
        m = cut(rgb, hsv, seeds, box, htol=pk.get("htol", 10), smin=pk.get("smin", 60), vmin=pk.get("vmin", 40), gmax=pk.get("gmax", 26))
    if pk.get("rect") and m.any():                          # a bar on a chart: the whole rectangle
        ys, xs = np.nonzero(m)
        m = np.zeros_like(m)
        m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
    if pk.get("fill"):                                      # labels, trees, text inside the object belong to it
        m = fill_holes(m)
    if pk.get("exclude"):                                   # things lying on top of the object (a rocket on a planet, a flag on a map)
        ex = Image.new("L", size, 0)
        dr = ImageDraw.Draw(ex)
        for poly in pk["exclude"]:
            dr.polygon([tuple(q) for q in poly], fill=255, outline=255, width=5)
        m = m & ~(np.asarray(ex) > 0)
    return m


def fill_holes(m):
    """Fill every part not reachable from the picture's border without crossing the mask."""
    pad = np.pad(~m, 1, constant_values=True).astype(np.uint8) * 255
    im = Image.fromarray(pad).copy()                       # a copy: floodfill does not write into an array-backed image
    ImageDraw.floodfill(im, (0, 0), 128)
    outside = np.asarray(im)[1:-1, 1:-1] == 128
    return ~outside


def land(hsv, seeds, box, sea, walls=()):
    """A continent on a map: everything that is not sea, connected to the seeds, inside the box.
    sea = [x, y] of a sea pixel (its hue, within 14, and any saturation over 35 counts as sea)."""
    h, s = hsv[..., 0].astype(np.int32), hsv[..., 1].astype(np.int32)
    h0 = h[sea[1], sea[0]]
    dh = np.minimum(np.abs(h - h0), 256 - np.abs(h - h0))
    ok = ~((dh <= 14) & (s > 35))
    bm = np.zeros(h.shape, bool)
    bm[box[1]:box[3], box[0]:box[2]] = True
    ok &= bm
    lab = Image.fromarray((ok * 255).astype(np.uint8)).copy()
    for w in walls:                                         # lines the continent must not cross (Suez: Africa | Asia)
        ImageDraw.Draw(lab).line([tuple(q) for q in w], fill=0, width=5)
    for sx, sy in seeds:
        ImageDraw.floodfill(lab, (sx, sy), 128)
    return np.asarray(lab) == 128


def changed(img, mask, pk):
    """The picture with this object fully changed (for the sheet)."""
    m = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
    if pk.get("tint"):
        col = Image.new("RGB", img.size, tuple(pk["tint"]))
        return Image.composite(Image.blend(img, col, 0.55), img, m)
    hs = np.asarray(img.convert("HSV")).copy()
    tot = (pk.get("hue", 150) + 180) % 360 - 180
    hs[..., 0] = (hs[..., 0].astype(int) + int(round(tot / 360 * 255))) % 256
    return Image.composite(Image.fromarray(hs, "HSV").convert("RGB"), img, m)


def checker(w, h, cell=16):
    t = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(t)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if (x // cell + y // cell) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=(226, 226, 232))
    return t


def main(group, sheet_dir, only=()):
    picks = json.loads((GAMES / f"picks_{group}.json").read_text(encoding="utf-8"))
    (GAMES / "masks").mkdir(exist_ok=True)
    sheet_dir = pathlib.Path(sheet_dir)
    sheet_dir.mkdir(parents=True, exist_ok=True)
    fb = ImageFont.truetype("arialbd.ttf", 26)
    fs = ImageFont.truetype("arialbd.ttf", 19)
    rows = []
    for pid, info in picks.items():
        if pid.startswith("_") or (only and pid not in only):
            continue
        im = Image.open(GAMES / "pictures" / group / info["file"]).convert("RGB")
        rgb, hsv = np.asarray(im), np.asarray(im.convert("HSV"))
        ov = im.convert("RGBA")
        after = im.copy()
        cuts = []
        for i, pk in enumerate(info["picks"]):
            m = pick_mask(rgb, hsv, pk, im.size)
            Image.fromarray((m * 255).astype(np.uint8)).save(GAMES / "masks" / f"{pid}_{i + 1}.png")
            edge = grow(m, 4) & ~m
            lay = Image.new("RGBA", im.size, COLS[i] + (0,))
            lay.putalpha(Image.fromarray((edge * 255).astype(np.uint8)))
            ov.alpha_composite(lay)
            if m.any():
                ys, xs = np.nonzero(m)
                x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
                ImageDraw.Draw(ov).text((int(x0), max(0, int(y0) - 36)), str(i + 1), font=fb, fill=COLS[i], stroke_width=4, stroke_fill=(0, 0, 0))
                c = im.crop((x0, y0, x1, y1)).convert("RGBA")
                c.putalpha(Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8)))
                after = changed(after, m, pk)
            else:
                c = Image.new("RGBA", (10, 10))
            cuts.append((pk["name"], c, round(float(m.mean()) * 100, 2)))
            print(pid, i + 1, pk["name"], f"{float(m.mean()) * 100:.2f}% of picture", flush=True)
        rows.append((pid, info, ov.convert("RGB"), cuts, after))
    # sheets: 3 pictures each
    RW, RH, CW = 640, 360, 230
    for b in range(0, len(rows), 3):
        part = rows[b:b + 3]
        sheet = Image.new("RGB", (RW * 2 + 3 * (CW + 10) + 40, len(part) * (RH + 50) + 10), (246, 246, 250))
        d = ImageDraw.Draw(sheet)
        for j, (pid, info, ov, cuts, after) in enumerate(part):
            y = 10 + j * (RH + 50)
            d.text((12, y), f"{pid}: {info['place']}", font=fb, fill=(20, 20, 50))
            sheet.paste(ov.resize((RW, RH)), (10, y + 36))
            sheet.paste(after.resize((RW, RH)), (RW + 20, y + 36))
            for k, (name, c, pct) in enumerate(cuts):
                t = checker(CW, CW)
                cc = c.copy()
                cc.thumbnail((CW - 16, CW - 46), Image.LANCZOS)
                t.paste(cc, ((CW - cc.width) // 2, 34 + (CW - 46 - cc.height) // 2), cc)
                ImageDraw.Draw(t).rectangle([0, 0, CW, 28], fill=COLS[k])
                ImageDraw.Draw(t).text((6, 14), f"{k + 1}. {name}"[:24], font=fs, fill=(0, 0, 0), anchor="lm")
                sheet.paste(t, (2 * RW + 30 + k * (CW + 10), y + 36 + (RH - CW) // 2))
        sheet.save(sheet_dir / f"{group}_{b // 3 + 1}.jpg", quality=84)


if __name__ == "__main__" and sys.argv[1] != "reference":
    main(sys.argv[1], sys.argv[2], tuple(sys.argv[3:]))


def colour_name(h, s, v):
    """A plain colour name from hue (0-360), saturation and value (0-1)."""
    if v < 0.18:
        return "black"
    if s < 0.15:
        return "white" if v > 0.8 else "grey"
    if (h < 40 or h >= 345) and v < 0.5 and s > 0.3:
        return "brown" if 15 <= h < 40 else "dark red"
    for lim, name in ((15, "red"), (36, "orange"), (68, "yellow"), (160, "green"), (195, "teal"), (255, "blue"), (290, "purple"), (345, "pink"), (361, "red")):
        if h < lim:
            return name
    return "red"


def object_colours(img, mask, pk):
    a = np.asarray(img.convert("HSV")).astype(np.float32)[mask]
    hs = np.deg2rad(a[:, 0] / 255 * 360)
    h = (np.rad2deg(np.arctan2(np.sin(hs).mean(), np.cos(hs).mean())) + 360) % 360
    s, v = float(np.median(a[:, 1])) / 255, float(np.median(a[:, 2])) / 255
    before = colour_name(h, s, v)
    if pk.get("tint"):
        return before, "pink"
    tot = (pk.get("hue", 150) + 180) % 360 - 180
    return before, colour_name((h + tot) % 360, s * 0.85, v)


def reference(out_csv):
    """games/slow/reference.csv: every picture and its objects (Rahul, 8 Dec: 'create reference csv with all mapping')."""
    import csv
    rows = []
    for group in ("easy", "hard"):
        f = GAMES / f"picks_{group}.json"
        if not f.is_file():
            continue
        picks = json.loads(f.read_text(encoding="utf-8"))
        for pid, info in picks.items():
            if pid.startswith("_"):
                continue
            im = Image.open(GAMES / "pictures" / group / info["file"]).convert("RGB")
            for i, pk in enumerate(info["picks"]):
                mp = GAMES / "masks" / f"{pid}_{i + 1}.png"
                m = np.asarray(Image.open(mp)) > 127 if mp.is_file() else None
                before, after = object_colours(im, m, pk) if m is not None and m.any() else ("", "")
                rows.append([pid, info["file"], group, info["place"], i + 1, pk["name"], "slowly changes colour", before, after,
                             round(float(m.mean()) * 100, 2) if m is not None else "", f"masks/{pid}_{i + 1}.png", "", ""])
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["picture_id", "file", "group", "place", "object_no", "object", "change", "colour_before", "colour_after",
                    "size_percent_of_picture", "mask", "video", "round"])
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "reference":
    print(reference(GAMES / "reference.csv"), "objects")
