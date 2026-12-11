"""Equation videos: check an equation, or render one to an MP4 with sound.

    python render_equation.py check "2x^3 - 5x^2 + 2" -1.5 3
        prints JSON: {"ok": true, "crossings": [...], ...} or {"ok": false, "error": "..."}

    python render_equation.py render <folder> [--quality 720|1080]
        folder/spec.json holds {"expr", "x_min", "x_max", "title"}. Writes folder/status.json as it goes
        (stage: checking, picture, sound, joining, done, failed) and folder/video.mp4 when done.

Runs in the Chaos anim-venv (Manim, numpy). The Node side starts it detached and reads status.json.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import eqmath  # noqa: E402

LOCAL = Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "RSC Classroom"
ANIM_PY = LOCAL / "chaos" / "anim-venv" / "Scripts" / "python.exe"
CHAOS_FFMPEG = LOCAL / "chaos" / "venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries"


def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    exes = sorted(CHAOS_FFMPEG.glob("ffmpeg-*.exe"))
    if not exes:
        raise RuntimeError("ffmpeg not found (put ffmpeg on the PATH or install imageio-ffmpeg in the Chaos venv).")
    return str(exes[-1])


def write_status(folder: Path, **kw):
    data = {"stage": kw.pop("stage"), "updated": time.strftime("%Y-%m-%dT%H:%M:%S"), **kw}
    tmp = folder / "status.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, folder / "status.json")


def check(expr: str, x_min: float, x_max: float) -> dict:
    return eqmath.analyse(expr, float(x_min), float(x_max))


def render(folder: Path, quality: str) -> None:
    spec_path = folder / "spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    write_status(folder, stage="checking")
    res = check(spec["expr"], spec["x_min"], spec["x_max"])
    if not res["ok"]:
        write_status(folder, stage="failed", error=res["error"])
        return
    spec["crossings"] = res["crossings"]
    spec["y_min"], spec["y_max"] = res["y_min"], res["y_max"]
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")

    ff = ffmpeg()
    env = dict(os.environ)
    env["PATH"] = str(Path(ff).parent) + os.pathsep + env.get("PATH", "")
    env["EQ_SPEC"] = str(spec_path)
    work = folder / "work"
    work.mkdir(exist_ok=True)

    # the scene's timeline (its holds and total length) comes from the scene module itself
    info = subprocess.run([str(ANIM_PY), "equation_scene.py"], cwd=HERE, env=env, capture_output=True, text=True)
    if info.returncode != 0:
        write_status(folder, stage="failed", error="The scene could not be set up: " + info.stderr.strip()[-400:])
        return
    timing = json.loads(info.stdout.strip().splitlines()[-1])

    write_status(folder, stage="picture", total=timing["total"])
    qflag = "-qh" if quality == "1080" else "-qm"
    r = subprocess.run(
        [str(ANIM_PY), "-m", "manim", qflag, "--fps", "30", "--media_dir", str(work), "equation_scene.py", "EquationSweep"],
        cwd=HERE, env=env, capture_output=True, text=True,
    )
    picture = next((work / "videos" / "equation_scene").rglob("EquationSweep.mp4"), None)
    if r.returncode != 0 or picture is None:
        write_status(folder, stage="failed", error="The picture could not be rendered: " + (r.stderr or r.stdout).strip()[-400:])
        return

    write_status(folder, stage="sound", total=timing["total"])
    wav = folder / "sound.wav"
    code = (
        "import sys; sys.path.insert(0, r'%s'); import sound; "
        "sound.build_mix(r'%s', %r, %r)" % (str(HERE), str(wav), timing["events"], timing["total"])
    )
    s = subprocess.run([str(ANIM_PY), "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
    if s.returncode != 0:
        write_status(folder, stage="failed", error="The sound could not be made: " + s.stderr.strip()[-400:])
        return

    write_status(folder, stage="joining", total=timing["total"])
    out = folder / "video.mp4"
    j = subprocess.run([ff, "-y", "-v", "error", "-i", str(picture), "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], capture_output=True, text=True)
    if j.returncode != 0 or not out.exists():
        write_status(folder, stage="failed", error="Joining picture and sound failed: " + j.stderr.strip()[-400:])
        return
    write_status(folder, stage="done", total=timing["total"], crossings=len(res["crossings"]))


def main(argv):
    if len(argv) >= 5 and argv[1] == "check":
        print(json.dumps(check(argv[2], float(argv[3]), float(argv[4]))))
        return 0
    if len(argv) >= 3 and argv[1] == "render":
        quality = "1080" if "--quality" in argv and argv[argv.index("--quality") + 1] == "1080" else "720"
        folder = Path(argv[2])
        try:
            render(folder, quality)
        except Exception as e:  # keep the status honest if anything unexpected happens
            write_status(folder, stage="failed", error=f"{type(e).__name__}: {e}")
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
