"""the menu of a Blu-ray as a player shows it: the picture of its clip, and over it what libbluray draws (the chosen button): hd.py <project> <out.png>"""
import ctypes, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests import bluray_sim as B
from PIL import Image
d, out = sys.argv[1:3]
base = Image.open(glob.glob(d + "/out/.work/menus/top.base.png")[0]).convert("RGB")
pics = []
def overlay(_h, ov):
    if not ov: return
    o = ov.contents
    if o.plane != B.OVERLAY_IG or o.cmd != B.OVERLAY_DRAW or not o.img: return
    px = bytearray(o.w * o.h * 4); done = i = 0
    while done < o.w * o.h:
        e = o.img[i]; i += 1
        if e.len == 0: continue
        c = o.palette[e.color]
        y, cb, cr = (c.Y - 16) * 1.16438, c.Cb - 128, c.Cr - 128           # BT.709, studio range
        r, g, b = y + 1.79274 * cr, y - 0.21325 * cb - 0.53291 * cr, y + 2.11240 * cb
        q = bytes(max(0, min(255, round(v))) for v in (r, g, b)) + bytes([c.T]); px[done * 4:(done + e.len) * 4] = q * e.len; done += e.len
    pics.append((o.x, o.y, Image.frombytes("RGBA", (o.w, o.h), bytes(px))))
lib = B.load_library()
cls = [c for c in vars(B).values() if isinstance(c, type) and hasattr(c, "play")][0]
disc = cls(lib, d + "/out"); proc = B.OVERLAY_PROC(overlay)
lib.bd_register_overlay_proc(disc.bd, None, proc); assert lib.bd_play(disc.bd)
buf = ctypes.create_string_buffer(6144 * 16); ev = B.Event(); idle = 0
for _ in range(4000):
    n = lib.bd_read_ext(disc.bd, buf, len(buf), ctypes.byref(ev))
    if n < 0 or idle > 300: break
    idle = idle + 1 if pics and n == 0 else idle
    if pics and _ > 1500: break
disc.close()
for x, y, im in pics: base.paste(im, (x, y), im)
base.save(out); print(out, base.size, [(x, y, im.size) for x, y, im in pics][:4])
