"""Whiteboard maths video: narration -> board animation -> MP4.

    <chaos venv python> make.py <video folder>          e.g. make.py euler_sum
    <chaos venv python> make.py <video folder> --still   only a few still frames, to check the layout

The video folder holds script.json (title, voice, speed and one narration "beat" per step) and
board.py (what is drawn on the whiteboard, beat by beat). The work files (audio, timing, Manim's
media) go to %LOCALAPPDATA%\\RSC Classroom\\edu\\whiteboard\\<folder>; the finished video goes to
src/Edu videos/videos/whiteboard/ (kept out of git). No music: Rahul adds his own.
"""
import json, os, pathlib, re, shutil, subprocess, sys, time

import numpy as np
import soundfile as sf
import imageio_ffmpeg

HERE = pathlib.Path(__file__).resolve().parent
EDU = HERE.parent
sys.path.insert(0, str(EDU.parent / "Chaos creators" / "engine"))
import quiz_video as qv  # noqa: E402  (Kokoro voice)

HOME = pathlib.Path(os.environ.get("CHAOS_HOME") or pathlib.Path(os.environ["LOCALAPPDATA"]) / "RSC Classroom" / "chaos")
ANIM_PY = HOME / "anim-venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LEAD, TAIL = 0.4, 0.9          # silence before / after each beat's narration (s): time to look at the board


def weight(w):
    """How long a word takes, roughly: its letters, plus a pause after punctuation."""
    return max(2, len(re.sub(r"[^A-Za-z0-9]", "", w))) + (5 if re.search(r"[.?!:]$", w) else 2.5 if re.search(r"[,;]$", w) else 0)


def narrate(script, work):
    voice = qv.Voice({"voice": script.get("voice", "af_heart")}, HOME / "models")
    speed = float(script.get("speed", 1.0))
    parts, beats, t = [], [], 0.0
    for b in script["beats"]:
        say = re.sub(r"\s+", " ", b["say"]).strip()
        s = voice.say(say, speed=speed)
        talk = len(s) / qv.SR
        dur = LEAD + talk + TAIL + float(b.get("hold", 0))
        clip = np.zeros(int(round(dur * qv.SR)), np.float32)
        a = int(LEAD * qv.SR)
        clip[a:a + len(s)] += s
        parts.append(clip)
        raw = say.split()
        total = sum(weight(w) for w in raw) or 1
        at, words = t + LEAD, []
        for w in raw:
            d = talk * weight(w) / total
            words.append({"w": w, "start": round(at, 3), "end": round(at + d, 3)})
            at += d
        beats.append({"id": b["id"], "start": round(t, 3), "dur": round(dur, 3), "talk": [round(t + LEAD, 3), round(t + LEAD + talk, 3)], "words": words})
        t = len(np.concatenate(parts)) / qv.SR
        print(f"[voice] {b['id']}: {dur:.1f} s", flush=True)
    audio = np.clip(np.concatenate(parts), -0.98, 0.98)
    sf.write(str(work / "audio.wav"), audio, qv.SR)
    (work / "timing.json").write_text(json.dumps({"total": round(t, 3), "beats": beats}, indent=1), encoding="utf-8")
    return t


EDU_HOME = pathlib.Path(os.environ.get("EDU_HOME") or pathlib.Path(os.environ["LOCALAPPDATA"]) / "RSC Classroom" / "edu")


def channel_name():
    """The Edu channel's name: Settings, else the connected YouTube channel's title."""
    for f, key in ((EDU_HOME / "settings.json", "channelName"), (HOME / "youtube-edu.json", "channelTitle")):
        try:
            v = (json.loads(f.read_text(encoding="utf-8")).get(key) or "").strip()
            if v:
                return v
        except (OSError, ValueError):
            pass
    return ""


def round_logo(work):
    """The Edu channel's logo cut to a circle (work/logo_round.png); none uploaded: no logo."""
    out = work / "logo_round.png"
    src = next(iter(sorted(EDU_HOME.glob("logo.*"))), None)
    if not src:
        out.unlink(missing_ok=True)
        return
    if out.exists() and out.stat().st_mtime > src.stat().st_mtime:
        return
    from PIL import Image, ImageDraw
    im = Image.open(src).convert("RGBA")
    w, h = im.size
    S = min(w, h)
    sq = im.crop(((w - S) // 2, (h - S) // 2, (w - S) // 2 + S, (h - S) // 2 + S))
    m = Image.new("L", (S * 4, S * 4), 0)
    ImageDraw.Draw(m).ellipse([0, 0, S * 4 - 1, S * 4 - 1], fill=255)
    sq.putalpha(Image.composite(sq.getchannel("A"), Image.new("L", (S, S), 0), m.resize((S, S), Image.LANCZOS)))
    sq.resize((600, 600), Image.LANCZOS).save(out)


def main(name, still=False):
    folder = (HERE / name).resolve()
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    work = pathlib.Path(os.environ["LOCALAPPDATA"]) / "RSC Classroom" / "edu" / "whiteboard" / name
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if not (work / "timing.json").exists() or os.environ.get("REVOICE") or (folder / "script.json").stat().st_mtime > (work / "timing.json").stat().st_mtime:
        total = narrate(script, work)
        print(f"[voice] done: {total:.1f} s", flush=True)
    round_logo(work)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "WB_WORK": str(work), "WB_FOLDER": str(folder), "WB_STILL": "1" if still else "",
           "WB_CHANNEL": channel_name()}
    r = subprocess.run([str(ANIM_PY), "-u", str(folder / "board.py")], cwd=str(HERE), env=env)
    if r.returncode:
        sys.exit("The animation failed (see above).")
    if still:
        print(f"[still] frames in {work / 'stills'}")
        return
    anim = work / "media" / "videos" / "board.mp4"
    out_dir = EDU / "videos" / "whiteboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (re.sub(r'[<>:"/\\|?*]', "", script["title"]) + ".mp4")
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", str(anim), "-i", str(work / "audio.wav"),
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("Joining picture and sound failed: " + r.stderr[-600:])
    shutil.rmtree(work / "media" / "partial", ignore_errors=True)
    print(f"[done] {out} ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], "--still" in sys.argv)
