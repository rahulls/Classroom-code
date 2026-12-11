"""Make an EXPLANATION video (Edu → Explanations): explanation.json + diagram.py -> video.mp4.

    <chaos venv python> explain_make.py <folder> [--still]

<folder> (EDU_HOME\\explain\\<topic id>\\video) holds explanation.json and diagram.py (written by Claude from the
explanation). This writes script.json (the narration beats), records the narration (male voice, am_michael),
renders explain_board.py and joins picture and sound into <folder>\\video.mp4.
--still: no video, only a layout check: a still per step in work\\stills and every [check] problem.
Progress and the result go to <folder>\\status.json, which the app (src/modules/edu/explain-video.ts) reads:
  {"mode": "still"|"full", "stage": "voice"|"board"|"joining"|"done"|"failed", "problems": [...], "error": "..."}
"""
import json, os, pathlib, re, shutil, subprocess, sys, time, traceback
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make  # noqa: E402  (narrate, round_logo, channel_name, ANIM_PY)
import imageio_ffmpeg  # noqa: E402

VOICE, SPEED = "am_michael", 0.95       # Rahul's whiteboard voice (11 Dec)


def status(folder, **kw):
    kw["updated"] = datetime.now(timezone.utc).isoformat()
    tmp = folder / "status.json.tmp"
    tmp.write_text(json.dumps(kw, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, folder / "status.json")


def script_from(e, review=0.0):
    """The narration beats: intro, problem, s1..sN (one per step), recap, outro. review: seconds of silence after the
    recap, for the final top-to-bottom scroll of a proof that slid (explain_board.py, work/layout.json)."""
    beats = [{"id": "intro", "say": e["intro_say"]}, {"id": "problem", "say": e["question_say"]}]
    beats += [{"id": f"s{k + 1}", "say": st["say"]} for k, st in enumerate(e["steps"])]
    beats += [{"id": "recap", "say": e["recap_say"], **({"hold": round(review, 2)} if review else {})}, {"id": "outro", "say": e["outro_say"]}]
    for b in beats:
        # the voice says "sin" for sin: the narration says sine / cosine (Rahul, 11 Dec)
        b["say"] = re.sub(r"\bsin\b", "sine", re.sub(r"\bcos\b", "cosine", b["say"]))
    return {"title": e["title"], "kicker": e.get("kicker", ""), "voice": VOICE, "speed": SPEED, "beats": beats}


def layout_review(folder):
    """The pause the final scroll needs, from the still pass's work/layout.json (0 when the proof fits; None if unknown)."""
    f, ex = folder / "work" / "layout.json", folder / "explanation.json"
    if not f.exists() or f.stat().st_mtime < ex.stat().st_mtime:
        return None
    return float(json.loads(f.read_text(encoding="utf-8")).get("review", 0))


def voice_and_board(folder, e, still):
    """Narration (re-recorded only when the script changed), then explain_board.py. Returns (returncode, output)."""
    work = folder / "work"
    script = script_from(e, layout_review(folder) or 0.0)
    sj = folder / "script.json"
    old = sj.read_text(encoding="utf-8") if sj.exists() else ""
    new = json.dumps(script, ensure_ascii=False, indent=1)
    if new != old:
        sj.write_text(new, encoding="utf-8")
    status(folder, mode="still" if still else "full", stage="voice")
    if not (work / "timing.json").exists() or sj.stat().st_mtime > (work / "timing.json").stat().st_mtime:
        make.narrate(script, work)
    make.round_logo(work)
    status(folder, mode="still" if still else "full", stage="board")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "WB_WORK": str(work), "WB_FOLDER": str(folder), "WB_STILL": "1" if still else "",
           "WB_CHANNEL": make.channel_name()}
    shutil.rmtree(work / "stills", ignore_errors=True)
    r = subprocess.run([str(make.ANIM_PY), "-u", str(HERE / "explain_board.py")], cwd=str(HERE), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main(folder, still):
    mode = "still" if still else "full"
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    e = json.loads((folder / "explanation.json").read_text(encoding="utf-8"))
    t0 = time.time()
    if not still and layout_review(folder) is None:
        voice_and_board(folder, e, True)               # the still pass measures the proof (does it slide? how far?)
    code, out = voice_and_board(folder, e, still)      # full: the narration now has the pause the final scroll needs
    (folder / f"{mode}.log").write_text(out, encoding="utf-8")
    problems = sorted({ln.strip() for ln in out.splitlines() if ln.startswith("[check]")}, key=out.find)
    if code:
        tb = out[out.rfind("Traceback"):] if "Traceback" in out else out[-2500:]
        status(folder, mode=mode, stage="failed", problems=problems, error=("The board failed:\n" + tb)[-3500:])
        return 1
    if still:
        status(folder, mode=mode, stage="done", problems=problems, stills=sorted(p.name for p in (work / "stills").glob("*.png")))
        return 0
    status(folder, mode=mode, stage="joining", problems=problems)
    anim = work / "media" / "videos" / "board.mp4"
    tmp = folder / "video.tmp.mp4"
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", str(anim), "-i", str(work / "audio.wav"),
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(tmp)]
    j = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if j.returncode:
        status(folder, mode=mode, stage="failed", problems=problems, error="Joining picture and sound failed: " + j.stderr[-600:])
        return 1
    os.replace(tmp, folder / "video.mp4")
    shutil.rmtree(work / "media" / "partial", ignore_errors=True)
    total = json.loads((work / "timing.json").read_text(encoding="utf-8"))["total"]
    status(folder, mode=mode, stage="done", problems=problems, seconds=round(total, 1), took=round(time.time() - t0))
    return 0


if __name__ == "__main__":
    f = pathlib.Path(sys.argv[1]).resolve()
    try:
        sys.exit(main(f, "--still" in sys.argv))
    except Exception:
        status(f, mode="still" if "--still" in sys.argv else "full", stage="failed", error=traceback.format_exc()[-3000:])
        sys.exit(1)
