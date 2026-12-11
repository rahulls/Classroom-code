"""Build the cubic sweep video: render with Manim, make the sound, join them into one MP4.

    python build.py            full HD, 30 fps (1920 x 1080), about 30 seconds of video
    python build.py --preview  quick 480p check

Needs the Chaos anim-venv (Manim, numpy) and an ffmpeg binary: imageio_ffmpeg from the Chaos venv is used if
ffmpeg is not on the PATH. Work files go in %LOCALAPPDATA%\\RSC Classroom\\edu\\cubic.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "RSC Classroom"
WORK = LOCAL / "edu" / "cubic"
OUT = HERE.parent / "videos" / "cubic" / "cubic_sweep_wide.mp4"
ANIM_PY = LOCAL / "chaos" / "anim-venv" / "Scripts" / "python.exe"
CHAOS_FFMPEG = LOCAL / "chaos" / "venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries"


def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    exes = sorted(CHAOS_FFMPEG.glob("ffmpeg-*.exe"))
    if not exes:
        sys.exit("ffmpeg not found: put ffmpeg on the PATH.")
    return str(exes[-1])


def main():
    preview = "--preview" in sys.argv
    WORK.mkdir(parents=True, exist_ok=True)
    ff = ffmpeg()
    env = dict(os.environ)
    env["PATH"] = str(Path(ff).parent) + os.pathsep + env.get("PATH", "")

    # 1. picture
    quality = ["-ql"] if preview else ["-r", "1920,1080"]
    subprocess.run([str(ANIM_PY), "-m", "manim", *quality, "--fps", "30", "--media_dir", str(WORK), "cubic_wide.py", "CubicWide"], cwd=HERE, env=env, check=True)
    picture = next((WORK / "videos" / "cubic_wide").rglob("CubicWide.mp4"))

    # 2. sound
    sound = WORK / "cubic_sound.wav"
    env["CUBIC_MODULE"] = "cubic_wide"
    subprocess.run([str(ANIM_PY), "audio.py", str(sound)], cwd=HERE, env=env, check=True)

    # 3. join
    OUT.parent.mkdir(parents=True, exist_ok=True)
    final = OUT if not preview else WORK / "cubic_wide_preview.mp4"
    subprocess.run([ff, "-y", "-v", "error", "-i", str(picture), "-i", str(sound), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final)], check=True)
    print("written", final)


if __name__ == "__main__":
    main()
