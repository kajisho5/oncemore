import numpy as np, soundfile as sf, sys
def flux(p,lo,hi,t0,t1):
    x,sr=sf.read(p,always_2d=True); m=x.mean(1)[int(max(0,t0-.05)*sr):int((t1+.05)*sr)]; W=384; H=48
    n=(len(m)-W)//H; w=np.hanning(W); idx=np.arange(W)[None,:]+H*np.arange(n)[:,None]
    S=np.abs(np.fft.rfft(m[idx]*w,axis=1)); f=np.fft.rfftfreq(W,1/sr); S=np.log10(S[:,(f>=lo)&(f<hi)]+1e-3); d=np.maximum(np.diff(S,axis=0,prepend=S[:1]),0).sum(1)
    d=np.convolve(d,np.ones(5)/5,'same')
    return d, max(0,t0-.05)*1000+W/2/sr*1000   # ms of sample 0 (the window's middle)
def comb(p,t0,t1,step=400,lo=1500,hi=16000):
    d,o=flux(p,lo,hi,t0,t1); r=np.zeros(step)
    for i,v in enumerate(d): r[int(round(i+o))%step]+=v
    k=int(np.argmax(r)); return (k if k<step/2 else k-step), r
B='audio/suno/b.wav'; E='audio/suno/dl/ext.wav'
if __name__=='__main__':
    for n,p,a,b in (('source 19.2-38.4',B,19.2,38.4),('source 38.4-51.2',B,38.4,51.2),('ext 6.4-16',E,6.4,16.),('ext 16-25.6',E,16.,25.6),('ext 25.6-32',E,25.6,32.)):
        for st in (400,1600):
            k,r=comb(p,a,b,st); print(f'{n:18s} step {st}: strongest at {k:+d} ms', 'next', [int(q) if q<st/2 else int(q)-st for q in np.argsort(r)[::-1][:40:8]])
    for p,ts in ((B,(6.4,19.2,38.4,51.2,60.8,64.0)),(E,(0.0,3.2,6.4,8.0,9.6,12.8,19.2,25.6,28.8,32.0))):
        for t in ts:
            d,o=flux(p,1500,16000,t-.08,t+.08); print(p[-7:],t,'onset',round(float(np.argmax(d)+o-t*1000),1),'ms',round(float(d.max()),1))
