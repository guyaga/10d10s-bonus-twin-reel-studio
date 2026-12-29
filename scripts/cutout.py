"""Cut the presenter out of a talking clip: mp4 -> transparent WebM (VP9 with alpha), audio kept.
Used for Avatar 6 clips (a picture made to talk), which HeyGen returns with their background.

usage: python -I -X utf8 cutout.py clip.mp4 presenter.webm [--width 1280] [--model u2net_human_seg]
Runs on the CPU with rembg: about 0.5-1.5 s per frame, so a 20 s clip takes a few minutes. Free.
"""
import argparse, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import fail

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("src"); p.add_argument("out")
p.add_argument("--width", type=int, default=1280, help="output width; height follows the clip (default 1280)")
p.add_argument("--model", default="u2net_human_seg", help="rembg model: u2net_human_seg (people) or isnet-general-use")
a = p.parse_args()

try:
    import numpy as np
    from PIL import Image
    from rembg import new_session, remove
except ImportError as e:
    fail(f"A Python package is missing ({e.name})", "run setup.py again: it installs rembg, numpy and pillow")
if not shutil.which("ffmpeg"):
    fail("ffmpeg is not installed", "run setup.py again")

fps = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                      "-of", "csv=p=0", a.src], capture_output=True, text=True).stdout.strip() or "25"
tmp = tempfile.mkdtemp(prefix="cutout_")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.src, "-vf", f"scale={a.width}:-2", f"{tmp}/f_%05d.png"], check=True)
frames = sorted(f for f in os.listdir(tmp) if f.startswith("f_"))
session = new_session(a.model)
prev = None
for i, f in enumerate(frames):
    im = Image.open(os.path.join(tmp, f)).convert("RGB")
    m = np.asarray(remove(im, session=session, only_mask=True), dtype=np.float32)
    if prev is not None:                       # a little temporal smoothing stops the edge from flickering
        m = 0.65 * m + 0.35 * prev
    prev = m
    rgba = np.dstack([np.asarray(im), m.clip(0, 255).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(os.path.join(tmp, "a" + f[1:]))
    if i % 50 == 0:
        print(f"  {i}/{len(frames)} frames", flush=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", f"{tmp}/a_%05d.png", "-i", a.src,
                "-map", "0:v", "-map", "1:a?", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "4M",
                "-auto-alt-ref", "0", "-c:a", "libopus", "-shortest", a.out], check=True)
shutil.rmtree(tmp, ignore_errors=True)
print(f"saved {a.out} ({len(frames)} frames, transparent)")
