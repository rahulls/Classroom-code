"""Satisfying videos engine.

    python run.py <item_dir>                 render <item_dir>/plan.json -> video.mp4 (+ frames/, result.json)
    python run.py <item_dir> --promo          only the channel promo (plan.json: channel, key, fps)
    python run.py <item_dir> --thumb <text>  fallback thumbnail from the best frame -> thumbnail.jpg

Progress goes to progress.json ({stage, percent, message, updated}); a failure writes error.txt.
The picture is drawn with cairo and encoded with PyAV (libx264); the sound is mixed from the
scenes' collision events (sound.py) and joined to the picture with ffmpeg at the end.
"""
import glob
import json
import math
import os
import subprocess
import sys
import time
import traceback

import av
import cairo
import numpy as np

from common import DH, DW, Palette, background_surface, ease_in_out, pill, text, text_width
from promo import PROMO, Promo
from scenes import SCENES
from sound import Mixer, note

INTRO = 4.0
OUTRO = 7.0
FADE = 0.5


def ffmpeg_exe():
    if os.environ.get("SATISFY_FFMPEG") and os.path.exists(os.environ["SATISFY_FFMPEG"]):
        return os.environ["SATISFY_FFMPEG"]
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    home = os.environ.get("CHAOS_HOME") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "RSC Classroom", "chaos")
    found = glob.glob(os.path.join(home, "venv", "Lib", "site-packages", "imageio_ffmpeg", "binaries", "ffmpeg*.exe"))
    if found:
        return found[0]
    return "ffmpeg"


class Progress:
    def __init__(self, folder):
        self.file = os.path.join(folder, "progress.json")
        self.last = 0

    def __call__(self, stage, percent, message, force=False):
        now = time.time()
        if not force and now - self.last < 1.0:
            return
        self.last = now
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"stage": stage, "percent": round(percent, 1), "message": message, "updated": now}, f)
        for _ in range(20):
            try:
                os.replace(tmp, self.file)
                return
            except OSError:
                time.sleep(0.02)


def draw_intro(ctx, t, plan, pal):
    a = min(1.0, t / 0.6) * min(1.0, (INTRO - t) / 0.6)
    s = 0.9 + 0.1 * ease_in_out(t / 1.2)
    ctx.save()
    ctx.translate(DW / 2, DH / 2 - 30)
    ctx.scale(s, s)
    title = plan.get("intro_text") or plan.get("title") or "Oddly Satisfying"
    size = 110
    while text_width(ctx, title, size) > 1700 and size > 50:
        size -= 6
    text(ctx, title, 0, 0, size, pal.ink, a)
    sub = plan.get("intro_sub") or f"{len(plan['scenes'])} satisfying simulations"
    text(ctx, sub, 0, 110, 46, pal.ink, a * 0.75, bold=False)
    ctx.restore()


def draw_outro(ctx, t, plan, pal):
    a = min(1.0, t / 0.6) * min(1.0, (OUTRO - t) / 0.8)
    n = len(plan["scenes"])
    text(ctx, plan.get("outro_text") or "Which one was the most satisfying?", DW / 2, DH / 2 - 90, 84, pal.ink, a)
    text(ctx, f"Comment a number from 1 to {n}", DW / 2, DH / 2 + 20, 52, pal.ink, a * 0.85, bold=False)
    text(ctx, plan.get("outro_sub") or "A new one every day: subscribe so you don't miss it", DW / 2, DH / 2 + 120, 40, pal.ink, a * 0.65, bold=False)


def draw_label(ctx, k, n, title, hud, local, dur, pal):
    # big title card at the start of the scene
    if local < 2.4:
        a = min(1.0, local / 0.3) * min(1.0, (2.4 - local) / 0.6)
        text(ctx, f"{k + 1}. {title}", DW / 2, 70, 64, pal.ink, a, outline=(pal.bg[0], 10))
    # small pill top-left after it
    a = clamp(local - 2.0, 0, 0.5) * 2 * clamp(dur - local, 0, 0.5) * 2
    if a > 0:
        label = f"{k + 1}/{n}  {title}"
        w = text_width(ctx, label, 30) + 44
        pill(ctx, 36, 28, w, 50, pal.bg[0], 0.55 * a)
        text(ctx, label, 58, 53, 30, pal.ink, 0.92 * a, align="left")
    if hud and local > 2.0:
        a = clamp(local - 2.0, 0, 0.5) * 2 * clamp(dur - local, 0, 0.5) * 2
        w = text_width(ctx, hud, 30) + 44
        pill(ctx, DW - 36 - w, 28, w, 50, pal.bg[0], 0.55 * a)
        text(ctx, hud, DW - 58, 53, 30, pal.ink, 0.92 * a, align="right")
    # thin progress line at the bottom
    ctx.rectangle(0, DH - 6, DW * clamp(local / dur, 0, 1), 6)
    ctx.set_source_rgba(*pal.ink, 0.35)
    ctx.fill()


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def render(folder):
    plan = json.load(open(os.path.join(folder, "plan.json"), encoding="utf-8"))
    W = int(plan.get("width", 1920))
    H = int(plan.get("height", 1080))
    fps = int(plan.get("fps", 60))
    seed = int(plan.get("seed", 1))
    preview = bool(plan.get("preview"))
    prog = Progress(folder)
    promo_only = bool(plan.get("promo_only"))
    specs = [s for s in plan.get("scenes", []) if s.get("type") in SCENES]
    if not specs and not promo_only:
        raise RuntimeError("The plan has no scenes the engine knows.")
    plan["scenes"] = specs
    bare = bool(plan.get("bare"))  # just the scenes at full quality: no intro, labels, outro or promo
    intro = 0.0 if preview or promo_only or bare else INTRO
    outro = 0.0 if preview or promo_only or bare else OUTRO
    promo_len = 0.0 if preview or bare or plan.get("promo") is False else PROMO
    segs = []
    t = intro
    for s in specs:
        d = float(max(8.0, min(150.0, float(s.get("seconds", 60)))))
        segs.append((t, d, s))
        t += d
    total = t + outro + promo_len
    promo_start = total - promo_len
    promo = None
    nframes = int(round(total * fps))
    mixer = Mixer(total)
    frames_dir = os.path.join(folder, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    video_tmp = os.path.join(folder, "video_noaudio.mp4")
    out = av.open(video_tmp, "w")
    st = out.add_stream("libx264", rate=fps)
    st.width, st.height = W, H
    st.pix_fmt = "yuv420p"
    st.options = {"preset": "ultrafast" if preview else "veryfast", "crf": "26" if preview else "19", "threads": "0"}

    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surf)
    scale = W / DW
    bgs = {}

    def bg(pal):
        if pal.name not in bgs:
            bgs[pal.name] = background_surface(pal, W, H)
        return bgs[pal.name]

    first_pal = Palette(specs[0].get("palette", "neon") if specs else "neon")
    t0 = time.time()
    seg_i = -1
    scene = None
    saved = set()
    if intro:
        for k, s in enumerate((5, 9, 12)):
            mixer.add(0.4 + k * 0.18, "bell", note(specs[0].get("key", "C"), s), 0.45, limit=False)
    for f in range(nframes):
        tt = f / fps
        # which part are we in?
        if promo_len and tt >= promo_start:
            part, pal = "promo", first_pal
            if promo is None:
                last_key = specs[-1].get("key", "C") if specs else plan.get("key", "C")

                def promo_emit(lt, kind, fr, gain, pan, limit=False, _s=promo_start):
                    mixer.add(_s + lt, kind, fr, gain, pan, limit=limit)

                promo = Promo(plan.get("channel", ""), last_key, seed, promo_emit, allowed=plan.get("promo_scenes"))
        elif tt < intro:
            part, pal = "intro", first_pal
        elif tt >= total - outro - promo_len:
            part, pal = "outro", Palette(specs[-1].get("palette", "neon"))
        else:
            part = "scene"
            while seg_i + 1 < len(segs) and tt >= segs[seg_i + 1][0]:
                seg_i += 1
                start, d, spec = segs[seg_i]
                pal = Palette(spec.get("palette", "neon"))
                rng = np.random.default_rng(seed * 1000 + seg_i * 17 + 3)

                def emit(lt, kind, fr, gain, pan, _s=start, _d=d):
                    if 0 <= lt <= _d:
                        mixer.add(_s + lt, kind, fr, gain, pan)

                scene = SCENES[spec["type"]](d, rng, pal, spec.get("key", "C"), spec.get("params") or {}, emit)
                if spec.get("title"):
                    scene.title = str(spec["title"])[:40]
                scene._pal = pal
                if not preview:
                    mixer.add(max(0.0, start - 0.35), "whoosh", 1, 0.8, limit=False)
            pal = scene._pal
        ctx.save()
        ctx.set_source_surface(bg(pal), 0, 0)
        ctx.paint()
        ctx.scale(scale, scale)
        if part == "intro":
            draw_intro(ctx, tt, plan, pal)
        elif part == "promo":
            promo.draw(ctx, tt - promo_start, 1.0 / fps)
        elif part == "outro":
            draw_outro(ctx, tt - (total - outro - promo_len), plan, pal)
        else:
            start, d, spec = segs[seg_i]
            local = tt - start
            scene.step(local, 1.0 / fps)
            scene.draw(ctx, local + 1.0 / fps)
            if not bare:
                draw_label(ctx, seg_i, len(segs), scene.title, scene.hud(), local, d, pal)
            # fade in / out
            a = max(0.0, 1 - local / FADE, 1 - (d - local) / FADE)
            if a > 0:
                ctx.rectangle(0, 0, DW, DH)
                ctx.set_source_rgba(0, 0, 0, min(1.0, a) * 0.92)
                ctx.fill()
            if seg_i not in saved and local >= d * 0.62:
                saved.add(seg_i)
                surf.flush()
                surf.write_to_png(os.path.join(frames_dir, f"scene{seg_i + 1}.png"))
                if preview and seg_i == 0:
                    try:
                        from PIL import Image

                        Image.open(os.path.join(frames_dir, "scene1.png")).convert("RGB").save(os.path.join(folder, "sample.jpg"), "JPEG", quality=86)
                    except Exception:  # noqa: BLE001
                        pass
        ctx.restore()
        surf.flush()
        frame = av.VideoFrame.from_ndarray(np.ndarray((H, W, 4), np.uint8, surf.get_data()), format="bgra")
        for p in st.encode(frame):
            out.mux(p)
        if f % 30 == 0:
            el = time.time() - t0
            rate = (f + 1) / max(el, 1e-3)
            left = (nframes - f) / max(rate, 1e-3)
            where = "Intro" if part == "intro" else "Ending" if part in ("outro", "promo") else f"Scene {seg_i + 1} of {len(segs)}: {scene.title}"
            prog("render", 2 + 90 * f / nframes, f"{where} · about {int(left // 60)} min {int(left % 60)} s left")
    for p in st.encode():
        out.mux(p)
    out.close()

    prog("audio", 93, "Mixing the sound", force=True)
    wav = os.path.join(folder, "audio.wav")
    mixer.finish(wav, total, segments=[(a, a + d) for a, d, _ in segs] + ([(promo_start, total)] if promo_len else []))
    prog("join", 97, "Joining picture and sound", force=True)
    final = os.path.join(folder, "video.mp4")
    tmp = final + ".part.mp4"
    r = subprocess.run(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", video_tmp, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", tmp],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError("ffmpeg could not add the sound: " + (r.stderr or "")[-400:])
    os.replace(tmp, final)
    for f in (video_tmp, wav):
        try:
            os.remove(f)
        except OSError:
            pass
    result = {
        "duration": total,
        "fps": fps,
        "width": W,
        "height": H,
        "frames": nframes,
        "sounds": mixer.count,
        "sounds_thinned": mixer.dropped,
        "render_seconds": round(time.time() - t0, 1),
        "scenes": [{"type": s["type"], "title": str(s.get("title") or SCENES[s["type"]].title), "start": round(a, 2), "seconds": round(d, 2)} for a, d, s in segs],
    }
    with open(os.path.join(folder, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
    prog("done", 100, "Finished", force=True)


def fallback_thumb(folder, label):
    """A thumbnail from a real frame of the video (used only when Canva can't make one)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    frames = sorted(glob.glob(os.path.join(folder, "frames", "scene*.png")))
    if not frames:
        raise RuntimeError("No frames to make a thumbnail from.")
    pick = frames[min(len(frames) - 1, 1)]
    im = Image.open(pick).convert("RGB").resize((1280, 720), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    font = None
    for name in ("seguibl.ttf", "segoeuib.ttf", "arialbd.ttf"):
        try:
            font = ImageFont.truetype(os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", name), 96)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    label = label.strip().upper()[:28]
    size = 96
    while d.textlength(label, font=font) > 1180 and size > 40:
        size -= 6
        font = font.font_variant(size=size)
    w = d.textlength(label, font=font)
    x, y = (1280 - w) / 2, 600 - size
    d.text((x, y), label, font=font, fill=(255, 255, 255), stroke_width=max(4, size // 12), stroke_fill=(0, 0, 0))
    im.save(os.path.join(folder, "thumbnail.jpg"), "JPEG", quality=92)


def fit_thumb(folder, src):
    """Canva's thumbnail -> thumbnail.jpg, 1280x720 (cropped to fill), under YouTube's 2 MB."""
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = im.size
    k = max(1280 / w, 720 / h)
    im = im.resize((max(1280, round(w * k)), max(720, round(h * k))), Image.LANCZOS)
    x = (im.size[0] - 1280) // 2
    y = (im.size[1] - 720) // 2
    im = im.crop((x, y, x + 1280, y + 720))
    out = os.path.join(folder, "thumbnail.jpg")
    for q in (92, 85, 75):
        im.save(out, "JPEG", quality=q)
        if os.path.getsize(out) < 1_900_000:
            break


if __name__ == "__main__":
    folder = sys.argv[1]
    try:
        if len(sys.argv) > 3 and sys.argv[2] == "--thumb":
            fallback_thumb(folder, sys.argv[3])
        elif len(sys.argv) > 2 and sys.argv[2] == "--promo":
            plan = json.load(open(os.path.join(folder, "plan.json"), encoding="utf-8"))
            plan["promo_only"] = True
            plan["scenes"] = []
            with open(os.path.join(folder, "plan.json"), "w", encoding="utf-8") as fh:
                json.dump(plan, fh)
            render(folder)
        elif len(sys.argv) > 3 and sys.argv[2] == "--fit":
            fit_thumb(folder, sys.argv[3])
        else:
            for f in ("error.txt", "result.json"):
                try:
                    os.remove(os.path.join(folder, f))
                except OSError:
                    pass
            render(folder)
    except Exception as e:  # noqa: BLE001
        with open(os.path.join(folder, "error.txt"), "w", encoding="utf-8") as fh:
            fh.write(f"{e}\n\n{traceback.format_exc()}")
        sys.exit(1)
