"""Generate attractive abstract sample media (stage-light bokeh) for the demo project."""
import subprocess, sys, math
import numpy as np
from PIL import Image, ImageFilter

W, H = 1280, 720
FPS = 30000 / 1001

PALETTES = {
    "amber": ((18, 8, 4), (60, 22, 8), [(255, 180, 80), (255, 120, 40), (255, 220, 150)]),
    "teal": ((3, 10, 20), (8, 40, 60), [(60, 200, 255), (40, 255, 200), (120, 140, 255)]),
    "rose": ((16, 4, 18), (60, 10, 50), [(255, 90, 170), (200, 80, 255), (255, 160, 200)]),
    "gold": ((10, 6, 2), (50, 34, 6), [(255, 210, 90), (255, 240, 180), (255, 150, 60)]),
}

yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def frame(pal, t, seed):
    top, bot, cols = PALETTES[pal]
    g = (yy / H)[..., None]
    img = np.array(top, np.float32) * (1 - g) + np.array(bot, np.float32) * g
    # spotlight cone from top center
    cx = W * 0.5 + 60 * math.sin(t * 0.4 + seed)
    spot = np.exp(-(((xx - cx) / (220 + yy * 0.45)) ** 2)) * (0.35 + 0.65 * (yy / H))
    img += spot[..., None] * np.array(cols[0], np.float32) * 0.28
    rng = np.random.default_rng(seed)
    for i in range(14):
        c = np.array(cols[i % len(cols)], np.float32)
        bx = rng.uniform(0, W) + 80 * math.sin(t * rng.uniform(0.2, 0.6) + i)
        by = rng.uniform(0, H) + 40 * math.cos(t * rng.uniform(0.2, 0.5) + i)
        r = rng.uniform(25, 90)
        a = rng.uniform(0.25, 0.6) * (0.75 + 0.25 * math.sin(t * 1.3 + i * 2))
        d = np.sqrt((xx - bx) ** 2 + (yy - by) ** 2)
        disk = np.clip((r - d) / 6 + 0.5, 0, 1) * (0.6 + 0.4 * np.clip(d / r, 0, 1))
        img += disk[..., None] * c * a
    # floor glow
    img += (np.exp(-((yy - H) / 120) ** 2))[..., None] * np.array(cols[1], np.float32) * 0.25
    return np.clip(img, 0, 255).astype(np.uint8)


def video(path, segs):
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", "30000/1001", "-i", "-",
                          "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000",
                          "-shortest", "-af", "volume=0.05",
                          "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", path],
                         stdin=subprocess.PIPE)
    for pal, secs, seed in segs:
        n = int(round(secs * FPS))
        for k in range(n):
            p.stdin.write(frame(pal, k / FPS, seed).tobytes())
    p.stdin.close()
    p.wait()


if __name__ == "__main__":
    out = sys.argv[1]
    video(f"{out}/sample_a.mp4", [("amber", 8, 1), ("teal", 8, 2), ("rose", 8, 3)])
    video(f"{out}/sample_b.mp4", [("gold", 12, 4)])
    # menu background 1920x1080: deep navy-violet with soft bokeh
    bg = np.zeros((1080, 1920, 3), np.float32)
    Y, X = np.mgrid[0:1080, 0:1920].astype(np.float32)
    g = (X / 1920 * 0.6 + Y / 1080 * 0.4)[..., None]
    bg += np.array((10, 14, 40), np.float32) * (1 - g) + np.array((52, 16, 70), np.float32) * g
    rng = np.random.default_rng(7)
    for i in range(26):
        c = np.array([(120, 150, 255), (200, 120, 255), (255, 170, 220)][i % 3], np.float32)
        bx, by, r = rng.uniform(900, 1920), rng.uniform(0, 1080), rng.uniform(20, 110)
        d = np.sqrt((X - bx) ** 2 + (Y - by) ** 2)
        bg += (np.clip((r - d) / 8 + 0.5, 0, 1))[..., None] * c * rng.uniform(0.08, 0.25)
    im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))
    im.save(f"{out}/menu_bg.png")
