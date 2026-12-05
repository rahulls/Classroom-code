"""Curious Facts (The Academy of Curious Minds): makes a science-facts video with the Chaos studio's
facts engine ("src/Chaos creators/engine/facts_video.py"), which is used as it is and never changed
from here. Only three things differ from a Chaos facts video, all set before the engine starts:
  - the fact pictures come from this video's own folder (job.json "images_dir"), not Chaos' images/;
  - the channel logo (job.json "source_logo") is fitted so the engine's round cut keeps its whole ring;
  - the channel name, voice and screen texts come in job.json "settings" (no kid voice, no Canva).

Run:  python curious_video.py <job-dir>                   make the video
      python curious_video.py thumbnail <job-dir> [seed]  design a new thumbnail
"""
import json, pathlib, sys, traceback

HERE = pathlib.Path(__file__).resolve().parent
CHAOS_ENGINE = HERE.parent.parent / "Chaos creators" / "engine"
sys.path.insert(0, str(CHAOS_ENGINE))

import facts_video as fv  # noqa: E402
import quiz_video as qv  # noqa: E402
from PIL import Image  # noqa: E402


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


def prepare(job_dir):
    job_dir = pathlib.Path(job_dir)
    spec = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    if spec.get("images_dir"):
        fv.IMAGES_DIR = pathlib.Path(spec["images_dir"])
    src = spec.get("source_logo")
    logo = (spec.get("settings") or {}).get("logo")
    if src and logo and pathlib.Path(src).is_file() and not pathlib.Path(logo).is_file():
        fit_logo(src, logo)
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
