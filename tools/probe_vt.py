import io, os, subprocess, sys
sys.path.insert(0, "copy")
from oncemore import bluray, h264disc
FF = ["ffmpeg", "-hide_banner", "-v", "error", "-y"]
SWIFT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe_vt.swift")
subprocess.run(["swiftc", "-O", SWIFT, "-o", "vt"], check=True)
def vt(p): return subprocess.run(["./vt", p], capture_output=True, text=True)
def ff(p):
    o = subprocess.run(FF + ["-i", p, "-map", "0:v", "-pix_fmt", "nv12", "-fps_mode", "passthrough", "-f", "framemd5", "-"],
                       capture_output=True, text=True).stdout
    return [x.split(",")[-1].strip() for x in o.splitlines() if x and x[0] != "#"]
CASES = {"high": "keyint=30:bframes=3:ref=4:weightp=2", "temporal": "keyint=30:bframes=3:ref=4:direct=temporal",
         "cavlc": "keyint=30:cabac=0:bframes=2", "slices": "keyint=30:slices=4:bframes=3:weightb=1",
         "opengop": "keyint=30:open-gop=1:bframes=3", "nob": "keyint=30:bframes=0:ref=1",
         "x264's own 1080i": "keyint=30:bframes=3:fake-interlaced=1:pic-struct=1"}
for name, x264 in CASES.items():
    subprocess.run(FF + ["-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30000/1001:d=3,noise=alls=10:allf=t,format=yuv420p",
                         "-c:v", "libx264", "-preset", "veryfast", "-b:v", "12M", "-maxrate", "20M", "-bufsize", "20M",
                         "-x264-params", x264, "-tag:v", "avc1", "src.mp4"], check=True)
    raw = subprocess.run(FF + ["-i", "src.mp4", "-map", "0:v:0", "-c:v", "copy", "-bsf:v", bluray.COPY_BSF, "-streamid",
                               "0:4113"] + bluray.m2ts_args("-"), capture_output=True, check=True).stdout
    out = io.BytesIO(); pics = h264disc.Pictures((30000, 1001), True, 41)
    if "own" in name: bluray.drop_nulls(io.BytesIO(raw), out)
    else: h264disc.Rewriter(pics)(io.BytesIO(raw), out)
    open("out.m2ts", "wb").write(out.getvalue())
    subprocess.run(FF + ["-i", "out.m2ts", "-map", "0:v", "-c", "copy", "-tag:v", "avc1", "out.mp4"], check=True)
    a, b, src = vt("src.mp4"), vt("out.mp4"), ff("src.mp4")
    x, y = a.stdout.split(), b.stdout.split()
    pic = {}
    for k, f in (("src", "src.mp4"), ("out", "out.mp4")):
        raw1 = subprocess.run(FF + ["-i", f, "-frames:v", "10", "-pix_fmt", "nv12", "-f", "rawvideo", "-"], capture_output=True).stdout
        subprocess.run(["./vt", f, k + ".yuv"], capture_output=True)
        raw2 = open(k + ".yuv", "rb").read()
        d = [abs(p - q) for p, q in zip(raw1[:1920 * 1080], raw2[:1920 * 1080])]
        pic[k] = f"first luma against ffmpeg: largest difference {max(d)}, {sum(1 for v in d if v)} pixels"
    print(f"{name}: VideoToolbox: source {len(x)}, rewritten {len(y)}, "
          f"{sum(p == q for p, q in zip(x, y))} alike; {'SAME' if x and x == y else 'DIFFERENT'}; {pic}", flush=True)
