"""Curious Facts (The Academy of Curious Minds): makes a science-facts video with the Chaos studio's
facts engine ("src/Chaos creators/engine/facts_video.py"), which is used as it is and never changed
from here. Only three things differ from a Chaos facts video, all set before the engine starts:
  - the fact pictures come from this video's own folder (job.json "images_dir"), not Chaos' images/;
  - the channel logo (job.json "source_logo") is fitted so the engine's round cut keeps its whole ring;
  - the channel name, voice and screen texts come in job.json "settings" (no kid voice, no Canva);
  - with the look "random", the intro and ending each get a background picked at random per video
    from Rahul's own backgrounds (job.json "backgrounds_dir": portrait ones for Shorts, landscape
    ones for long videos), a blurred picture of one of the video's facts, and for long videos the
    Chaos looks;
  - the voice may be a blend of Kokoro voices, e.g. "hf_alpha*0.6+af_heart*0.4" (an Indian voice
    mixed with an American one, read with American English pronunciation);
  - everything moves: sliding texts, swinging and floating pictures, drifting backgrounds, screens
    pushing each other out (curious_motion.py, installed for the drawing workers too);
  - with settings "style": "hooked" (curious_hook.py): hook first, question then answer per fact,
    teasers and comment prompts between facts, a short ending, two narrators ("voice2"), two
    stickers for a fact with a second picture;
  - settings "video_background": the video's own background behind the hook and the ending.

Run:  python curious_video.py <job-dir>                   make the video
      python curious_video.py thumbnail <job-dir> [seed]  design a new thumbnail
"""
import csv, json, math, pathlib, random, sys, traceback

HERE = pathlib.Path(__file__).resolve().parent
CHAOS_ENGINE = HERE.parent.parent / "Chaos creators" / "engine"
sys.path.insert(0, str(CHAOS_ENGINE))

import facts_video as fv  # noqa: E402
import quiz_video as qv  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
import curious_motion  # noqa: E402
import curious_hook  # noqa: E402

# At import, not in prepare(): the frames are drawn in spawned worker processes, which import this
# file again (as __mp_main__) but never run prepare().
curious_motion.install()
curious_hook.install()

PIC_EXT = {".jpg", ".jpeg", ".png", ".webp"}
SIZE = {"shorts": (1080, 1920), "youtube": (1920, 1080)}


def fit_logo(src, out):
    """quiz_video.round_logo() keeps a circle of radius 0.44 x the picture's width (made for the Chaos
    badge). A round channel logo fills its whole square, so shrink it onto a transparent square: its
    own circle then lands just inside the cut."""
    im = Image.open(src).convert("RGBA")
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    S = 1024
    inner = round(S * 0.875)
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    canvas.paste(sq.resize((inner, inner), Image.LANCZOS), ((S - inner) // 2, (S - inner) // 2 + 4))
    canvas.save(out)


_voice_init = qv.Voice.__init__


def _blended_voice_init(self, cfg, models_dir):
    """qv.Voice takes one Kokoro voice name; a "name*weight+name*weight" blend becomes its style vector."""
    _voice_init(self, cfg, models_dir)
    self.voice = curious_hook.voice_style(self.tts, self.voice)


qv.Voice.__init__ = _blended_voice_init


def blurred(src, out, W, H):
    """A fact's picture filled to the frame, heavily blurred, edges darkened (like facts_video's own-bg)."""
    im = Image.open(src).convert("RGB")
    s = max(W / im.width, H / im.height) * 1.1
    im = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(max(W, H) / 70))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    k = np.clip(1.0 - 0.45 * np.clip(r - 0.35, 0, None), 0.45, 1.0)[..., None]
    Image.fromarray((np.asarray(im, np.float32) * k).astype(np.uint8)).save(out)
    return str(out)


def random_backgrounds(job_dir, spec):
    """Intro and ending backgrounds for this video, picked at random (seeded by the video), or None
    when nothing fits (then the engine's plain look)."""
    fmt = spec.get("format", "shorts")
    W, H = SIZE.get(fmt, SIZE["shorts"])
    r = random.Random(f"{(spec.get('settings') or {}).get('seed', '')}-curious-bg")
    pool = []
    bdir = pathlib.Path(spec.get("backgrounds_dir") or "_none_")
    if bdir.is_dir():
        for p in sorted(bdir.iterdir()):
            if p.suffix.lower() not in PIC_EXT:
                continue
            try:
                w, h = Image.open(p).size
            except Exception:
                continue
            if (h > w) == (H > W):
                pool.append(str(p))
    if fmt == "youtube" and qv.LOOKS_DIR.is_dir():
        for look in sorted(qv.LOOKS_DIR.iterdir()):
            pool += [str(look / f"{k}-youtube.png") for k in ("intro", "outro") if (look / f"{k}-youtube.png").is_file()]
    # One of the video's own pictures, blurred
    pics = []
    try:
        with open(job_dir / "facts.csv", encoding="utf-8-sig") as f:
            pics = [row["image"] for row in csv.DictReader(f) if row.get("image")]
    except Exception:
        pass
    imgs = pathlib.Path(spec.get("images_dir") or "_none_")
    pics = [imgs / p for p in pics if (imgs / p).is_file()]
    if pics:
        (job_dir / "bg").mkdir(exist_ok=True)
        try:
            pool.append(blurred(r.choice(pics), job_dir / "bg" / "fact-blur.png", W, H))
        except Exception as e:
            print(f"[curious-bg] blurred picture: {e}", flush=True)
    if not pool:
        return None
    intro = r.choice(pool)
    rest = [p for p in pool if p != intro]
    outro = r.choice(rest) if rest else intro
    print(f"[curious-bg] intro {intro}, ending {outro} (from {len(pool)})", flush=True)
    return {"intro": intro, "outro": outro}


def prepare(job_dir):
    job_dir = pathlib.Path(job_dir)
    spec = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    if spec.get("images_dir"):
        fv.IMAGES_DIR = pathlib.Path(spec["images_dir"])
    src = spec.get("source_logo")
    logo = (spec.get("settings") or {}).get("logo")
    if src and logo and pathlib.Path(src).is_file() and not pathlib.Path(logo).is_file():
        fit_logo(src, logo)
    if str((spec.get("settings") or {}).get("style") or "") == "hooked":
        curious_hook.use_timeline()
    own_bg = str((spec.get("settings") or {}).get("video_background") or "")
    if own_bg and pathlib.Path(own_bg).is_file():
        # The video's own background (uploaded with it) behind the hook / intro and the ending
        print(f"[curious-bg] this video's own background {own_bg}", flush=True)
        qv.pick_templates = lambda cfg, fmt, seed, _b=own_bg: {"intro": _b, "outro": _b}
    elif str((spec.get("settings") or {}).get("templates") or "") == "random":
        bgs = random_backgrounds(job_dir, spec)
        if bgs:
            qv.pick_templates = lambda cfg, fmt, seed, _b=bgs: dict(_b)
    return spec


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "thumbnail":
        prepare(sys.argv[2])
        print(fv.design_thumbnail(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None))
        sys.exit(0)
    d = pathlib.Path(sys.argv[1])
    try:
        prepare(d)
        fv.main(d)
    except Exception as e:
        msg = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        (d / "error.txt").write_text(msg + "\n\n" + traceback.format_exc(), encoding="utf-8")
        try:
            qv.Job(d).progress("error", 0, 0, msg, force=True)
        except Exception:
            pass
        sys.exit(1)
