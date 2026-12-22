import sys, numpy as np, soundfile as sf
from PIL import Image, ImageDraw
x, sr = sf.read(sys.argv[1]); m = x.mean(1); out=sys.argv[2]
N=2048; H=480; w=np.hanning(N); F=len(m)//H-5
S=np.abs(np.fft.rfft(np.stack([m[i*H:i*H+N]*w for i in range(F)]),axis=1)); S=20*np.log10(S+1e-6)
fr=np.geomspace(30,16000,220); idx=(fr*N/sr).astype(int); I=S[:,idx].T[::-1]; I=np.clip((I+20)/60,0,1)
rows=[]; per=int(16*sr/H)   # 16 s a row = 10 bars
env=np.array([np.sqrt((m[i*H:(i+1)*H]**2).mean()) for i in range(F)])
for r in range(0,F,per):
    p=I[:,r:r+per]; a=np.zeros((220+50,per)); a[:220,:p.shape[1]]=p
    e=env[r:r+per]; 
    for i,v in enumerate(e): a[270-int(min(1,v*2.6)*48):270,i]=0.9
    rows.append(a)
A=np.vstack(rows); im=Image.fromarray((A*255).astype('uint8')).convert('RGB'); d=ImageDraw.Draw(im)
for r in range(len(rows)):
    for b in range(11):
        X=int(b*1.6*sr/H); t=r*16+b*1.6; d.line([(X,r*270),(X,r*270+269)],fill=(255,200,0) if b%1==0 else (90,90,0)); d.text((X+3,r*270+2),f"{int(t/1.6+.01)+1}  {t:.1f}",fill=(0,255,255))
im.save(out); print(im.size)
