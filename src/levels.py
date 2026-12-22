# level of a file, 0.2 s steps, 8 in a bar of 1.6 s
import numpy as np, soundfile as sf, sys
x,sr=sf.read(sys.argv[1],always_2d=True); m=x.mean(1); h=int(.2*sr)
lo=np.zeros_like(m); a=np.exp(-2*np.pi*90/sr); y=0.
n=len(m)//h
for b in range((n+7)//8):
    r=[]
    for k in range(8):
        s=m[(b*8+k)*h:(b*8+k+1)*h]
        if len(s)<h: break
        f=np.fft.rfft(s*np.hanning(len(s))); fr=np.fft.rfftfreq(len(s),1/sr); p=np.abs(f)**2
        tot=10*np.log10((s**2).mean()+1e-12); low=10*np.log10(p[fr<110].sum()/p.sum()+1e-9)
        r.append(f'{tot:6.1f}/{low:5.1f}')
    print(f'{b*1.6:5.1f}s '+' '.join(r))
