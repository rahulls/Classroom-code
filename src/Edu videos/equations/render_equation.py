"""Equation videos: check an equation, or render one to an MP4 with sound.

Explicit y = f(x) or parametric x = X(t), y = Y(t) (for example Lissajous curves).

    python render_equation.py checkjson '<spec json>'
        spec: {"mode": "explicit", "expr": "...", "x_min": .., "x_max": ..}
              or {"mode": "parametric", "x_expr": "...", "y_expr": "...", "params": {...}, "t_min": .., "t_max": ..}
        prints JSON: {"ok": true, "crossings": [...], ...} or {"ok": false, "error": "..."}

    python render_equation.py render <folder> [--quality 720|1080]
        folder/spec.json holds the spec above plus "title". Writes folder/status.json as it goes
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

SCENES = {
    "explicit": ("equation_scene.py", "EquationSweep", "equation_scene"),
    "parametric": ("parametric_scene.py", "ParametricSweep", "parametric_scene"),
}


def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    exes = sorted(CHAOS_FFMPEG.glob("ffmpeg-*.exe"))
    if not exes:
        raise RuntimeError("ffmpeg not found (put ffmpeg on the PATH or install imageio-ffmpeg in the Chaos venv).")
    return str(exes[-1])


CURRENT_STATUS = "status.json"  # the Shorts render keeps its own status file


def write_status(folder: Path, **kw):
    data = {"stage": kw.pop("stage"), "updated": time.strftime("%Y-%m-%dT%H:%M:%S"), **kw}
    tmp = folder / (CURRENT_STATUS + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, folder / CURRENT_STATUS)


def check_spec(spec: dict) -> dict:
    if spec.get("mode") == "parametric":
        return eqmath.analyse_parametric(spec["x_expr"], spec["y_expr"], spec.get("params") or {}, float(spec["t_min"]), float(spec["t_max"]))
    return eqmath.analyse(spec["expr"], float(spec["x_min"]), float(spec["x_max"]))


def render(folder: Path, quality: str, short: bool = False) -> None:
    global CURRENT_STATUS
    CURRENT_STATUS = "status-short.json" if short else "status.json"
    spec_path = folder / "spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    mode = "parametric" if spec.get("mode") == "parametric" else "explicit"
    scene_file, scene_class, scene_dir = SCENES[mode]
    write_status(folder, stage="checking")
    res = check_spec(spec)
    if not res["ok"]:
        write_status(folder, stage="failed", error=res["error"])
        return
    spec["crossings"] = res["crossings"]
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")

    ff = ffmpeg()
    env = dict(os.environ)
    env["PATH"] = str(Path(ff).parent) + os.pathsep + env.get("PATH", "")
    env["EQ_SPEC"] = str(spec_path)
    env["EQ_LAYOUT"] = "short" if short else "wide"
    work = folder / ("work-short" if short else "work")
    work.mkdir(exist_ok=True)

    info = subprocess.run([str(ANIM_PY), scene_file], cwd=HERE, env=env, capture_output=True, text=True)
    if info.returncode != 0:
        write_status(folder, stage="failed", error="The scene could not be set up: " + info.stderr.strip()[-400:])
        return
    timing = json.loads(info.stdout.strip().splitlines()[-1])

    write_status(folder, stage="picture", total=timing["total"])
    qflag = ["-r", "1080,1920"] if short else (["-qh"] if quality == "1080" else ["-qm"])
    r = subprocess.run(
        [str(ANIM_PY), "-m", "manim", *qflag, "--fps", "30", "--media_dir", str(work), scene_file, scene_class],
        cwd=HERE, env=env, capture_output=True, text=True,
    )
    picture = next((work / "videos" / scene_dir).rglob(f"{scene_class}.mp4"), None)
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
    out = folder / ("video-short.mp4" if short else "video.mp4")
    j = join(ff, picture, wav, out, spec, short=short)
    if j.returncode != 0 or not out.exists():
        write_status(folder, stage="failed", error="Joining picture and sound failed: " + j.stderr.strip()[-400:])
        return
    write_status(folder, stage="done", total=timing["total"], crossings=len(res["crossings"]))


def join(ff: str, picture: Path, wav: Path, out: Path, spec: dict, short: bool):
    """Picture + sound into the final MP4. With a channel logo, it sits in the bottom right corner for the whole video."""
    logo = spec.get("logo") or ""
    if not logo or not Path(logo).exists():
        return subprocess.run([ff, "-y", "-v", "error", "-i", str(picture), "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], capture_output=True, text=True)
    h = 170 if short else 100
    m = 36 if short else 24
    graph = f"[2:v]scale=-1:{h}[lg];[0:v][lg]overlay=W-w-{m}:H-h-{m}[v]"
    return subprocess.run([ff, "-y", "-v", "error", "-i", str(picture), "-i", str(wav), "-loop", "1", "-i", logo, "-filter_complex", graph, "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], capture_output=True, text=True)


def main(argv):
    if len(argv) >= 3 and argv[1] == "checkjson":
        print(json.dumps(check_spec(json.loads(argv[2]))))
        return 0
    if len(argv) >= 3 and argv[1] == "render":
        quality = "1080" if "--quality" in argv and argv[argv.index("--quality") + 1] == "1080" else "720"
        folder = Path(argv[2])
        try:
            render(folder, quality, short="--short" in argv)
        except Exception as e:  # keep the status honest if anything unexpected happens
            write_status(folder, stage="failed", error=f"{type(e).__name__}: {e}")
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
