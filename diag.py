import array, collections, subprocess, os, tempfile
d = tempfile.mkdtemp()
src = os.path.join(d, "faint.mkv")
sine = "1e-05*sin(2*PI*1000*t)"
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={sine}|{sine}:s=48000:d=3",
                "-c:a", "pcm_s24le", src], check=True)
def hist(args, fmt="s16le", typ="h"):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src] + args + ["-f", fmt, "-"],
                         capture_output=True, check=True).stdout
    a = array.array(typ, raw)
    c = collections.Counter(a)
    nz = [i for i, v in enumerate(a) if v]
    print(args, dict(c.most_common(6)), "first nonzero", nz[:5], "count", len(nz))
for chain in ["aformat=sample_fmts=fltp,aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo",
              "aformat=sample_fmts=fltp,aresample=48000:dither_method=0,aformat=sample_fmts=s16:channel_layouts=stereo",
              "aformat=sample_fmts=flt,aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo",
              "aformat=sample_fmts=dbl,aformat=sample_fmts=s16"]:
    hist(["-af", chain])
hist(["-af", "aformat=sample_fmts=fltp", "-c:a", "pcm_f32le"], "f32le", "f")
print(subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0])
