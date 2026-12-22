import subprocess, sys, time, concurrent.futures as cf
from trial_h264_fields import convert
FF=["ffmpeg","-hide_banner","-v","error","-y"]
def md5(p): return [l.split(",")[-1].strip() for l in subprocess.run(FF+["-i",p,"-f","framemd5","-"],capture_output=True,text=True).stdout.splitlines() if l and l[0]!="#"]
def fi(p): return subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=profile,level,field_order,width,height,has_b_frames,pix_fmt","-of","csv=p=0",p],capture_output=True,text=True).stdout.strip()
CASES={"high":"keyint=30:bframes=3:ref=4:weightp=2:b-pyramid=2","temporal":"keyint=30:bframes=3:ref=4:direct=temporal","cavlc":"keyint=30:cabac=0:bframes=2",
"slices":"keyint=30:slices=4:bframes=3:weightb=1","nodeblock":"keyint=30:no-deblock=1:ref=3","intra":"keyint=1","weights":"keyint=30:weightp=2:ref=3:bframes=0","main":"keyint=30:8x8dct=0:bframes=2:b-pyramid=0"}
def one(k):
    src=f"{k}.h264"; x="fade=in:0:20," if k=="weights" else ""
    import os
    if not os.path.exists(src): subprocess.run(FF+["-f","lavfi","-i","testsrc2=s=1920x1080:r=30000/1001:d=1.5,"+x+"noise=alls=12:allf=t,format=yuv420p","-c:v","libx264","-preset","fast","-threads","2","-level","4.1","-b:v","12M","-x264-params",CASES[k],"-f","h264",src],check=True)
    d=open(src,"rb").read(); t=time.time()
    try: n=convert(d)
    except Exception as e: return k,"ERR",repr(e)
    t=time.time()-t; open(k+".new.h264","wb").write(n); a,b=md5(src),md5(k+".new.h264")
    e=subprocess.run(FF+["-i",k+".new.h264","-f","null","-"],capture_output=True,text=True).stderr[:200]
    return k,"same" if a==b and a else "DIFFERENT",len(a),"pictures",f"{len(d)/1e6:.1f} MB in {t:.2f} s",fi(src),"->",fi(k+".new.h264"),e
with cf.ThreadPoolExecutor(2) as ex:
    for r in ex.map(one,CASES): print(*r)
