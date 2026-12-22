import soundfile as sf, numpy as np, scipy.signal as ss
x,sr=sf.read('audio/suno/b.wav'); m=x.mean(1); n=len(m)
def band(lo,hi):
    s=ss.butter(4,[lo,hi],'band',fs=sr,output='sos'); return ss.sosfilt(s,m)
L=band(30,120); M=band(200,2000); H=band(4000,14000); st=0.2
db=lambda a: 20*np.log10(np.sqrt((a*a).mean())+1e-9)
print('bar  t     low(8分ごと) | mid | high   全体')
for b in range(int(n/sr/1.6)):
    r=[]
    for B in (L,M,H): r.append(' '.join('%3d'%round(db(B[int((b*1.6+i*st)*sr):int((b*1.6+(i+1)*st)*sr)])) for i in range(8)))
    print('%2d %5.1f  %s | %s | %s  %5.1f'%(b+1,b*1.6,r[0],r[1],r[2],db(m[int(b*1.6*sr):int((b+1)*1.6*sr)])))
