# the sound of the film: the song cut to 59 bars of 1.6 s, everything that is heard on the picture, the long end, the master
import numpy as np, soundfile as sf, subprocess, sys, os
from scipy.signal import butter, sosfilt, sosfiltfilt, fftconvolve, resample_poly
R='/tmp/claude-0/s/917731324191/scratchpad/pv4'; B=1.6; LEN=59*B; SR=48000; N=int(LEN*SR); rng=np.random.default_rng(20)
A,sr=sf.read(R+'/audio/suno/b.wav',always_2d=True); E,s2=sf.read(R+'/audio/suno/dl/ext.wav',always_2d=True); assert sr==s2==SR
db=lambda g:10**(g/20)
def flt(x,kind,f,o=4): return sosfilt(butter(o,f,kind,fs=SR,output='sos'),x,axis=0)
def tm(d): return np.arange(int(d*SR))/SR
def bus(): return np.zeros((N+4*SR,2))
song,fx,wet=bus(),bus(),bus()
def put(b,x,t,g=0.,pan=0.):
    """x (one ear or two) at second t, g dB, pan -1..1 (a number, or one for every sample)"""
    if x.ndim==1: a=(np.clip(pan,-1,1)+1)*np.pi/4; x=np.stack([x*np.cos(a),x*np.sin(a)],1)*np.sqrt(2)*0.7071
    i=int(round(t*SR)); j=max(0,-i); i=max(0,i); e=min(len(b),i+len(x)-j)
    if e>i: b[i:e]+=x[j:j+e-i]*db(g)
def both(x,t,g=0.,pan=0.,send=-12.): put(fx,x,t,g,pan); put(wet,x,t,g+send,pan)
# ---- what things sound like
def boom(f0,f1,d,drive=1.6): t=tm(d*5); f=f1+(f0-f1)*np.exp(-t/0.045); y=np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t/d)*(1-np.exp(-t/0.0015)); return np.tanh(y*drive)/np.tanh(drive)
def noise(d): return rng.standard_normal(int(d*SR))
def air(d,f,q=0.55,amp=None):
    """noise through a band that moves: f a function of 0..1 giving Hz, q how wide (in octaves), amp how loud"""
    n,h=2048,512; x=noise(d+0.1); m=(len(x)-n)//h; o=np.zeros(len(x)); w=np.hanning(n); fr=np.maximum(np.fft.rfftfreq(n,1/SR),1.)
    for k in range(m): u=k/max(1,m-1); g=np.exp(-0.5*((np.log2(fr/f(u)))/q)**2); o[k*h:k*h+n]+=np.fft.irfft(np.fft.rfft(x[k*h:k*h+n]*w)*g)*w*(1. if amp is None else amp(u))
    o=o[:int(d*SR)]; return o/(np.abs(o).max()+1e-9)
def crack(k=1.): t=tm(0.12); y=flt(noise(0.12),'high',1300)*np.exp(-t/(0.006*k))+0.7*np.sin(2*np.pi*170/k*t)*np.exp(-t/(0.020*k)); return y/np.abs(y).max()
def metal(f,d=0.35): t=tm(d*5); y=sum(a*np.sin(2*np.pi*f*r*t+p)*np.exp(-t/(d*q)) for r,a,q,p in [(1,1,1,0),(2.27,.7,.8,1),(3.31,.55,.6,2),(4.74,.5,.45,.5),(6.8,.4,.3,3),(9.79,.3,.2,1.7)]); return y*(1-np.exp(-t/0.0008))/np.abs(y).max()
def glass(f,d=1.6): t=tm(d*4); y=sum(a*np.sin(2*np.pi*f*r*t)*np.exp(-t/(d*q)) for r,a,q in [(1,1,1),(2.32,.5,.6),(4.25,.3,.35),(6.63,.2,.22),(1.003,.6,.9)]); return y*(1-np.exp(-t/0.002))/np.abs(y).max()
def tick(f,d=0.004): t=tm(d*8); y=np.sin(2*np.pi*f*t)*np.exp(-t/d); return y
def stone(d=0.5,f=320): t=tm(d*4); y=flt(noise(d*4),'low',f)*np.exp(-t/d)*(1-np.exp(-t/0.003)); return y/np.abs(y).max()
def key(): t=tm(0.06); y=0.8*crack(0.5)[:len(t)]+0.6*np.sin(2*np.pi*410*t)*np.exp(-t/0.007); return y/np.abs(y).max()
def whip(t,g=-15.,d=0.46,side=1): x=air(d,lambda u:500*(2**(4.0*np.exp(-((u-0.5)/0.24)**2))),0.7,lambda u:np.exp(-((u-0.52)/0.17)**2)); both(x,t-d*0.52,g,side*np.linspace(-0.8,0.8,len(x)),-10)
def rise(t0,t1,g=-14.,f0=300,f1=7000): d=t1-t0; both(air(d,lambda u:f0*(f1/f0)**(u**1.4),0.8,lambda u:u**2.2),t0,g)
def fall(t,d,g=-14.,f0=6000,f1=200): both(air(d,lambda u:f0*(f1/f0)**(u**0.6),0.9,lambda u:np.exp(-3.4*u)),t,g)
# ---- the song: bar, file, from second, seconds
P=[(1,A,0.0,6.4),(5,A,6.4,1.6),(6,A,11.2,1.6),(7,A,38.4,12.8),(15,A,19.2,19.2),(27,A,51.2,6.4),(31,A,59.2,3.2),(33,E,3.2,28.8),(53,E,32.0,3.9)]
def piece(bar,x,s,d,fi,fo):
    a=int(round((s-fi)*SR)); n=int(round((d+fi+fo)*SR)); a0=max(a,0); y=x[a0:a+n].copy(); at=int(round(((bar-1)*B-fi)*SR))+(a0-a); i,j=int(2*fi*SR),int(2*fo*SR)
    if at>0: y[:i]*=np.sin(np.linspace(0,np.pi/2,i))[:,None]
    if len(y)>j: y[-j:]*=np.cos(np.linspace(0,np.pi/2,j))[:,None]
    at=max(at,0); song[at:at+len(y)]+=y
F=0.006
for k,(b,x,s,d) in enumerate(P): soft=b in (6,33); nx=P[k+1][0] in (6,33) if k+1<len(P) else False; piece(b,x,s,d,0.05 if soft else (0.002 if b==53 else F),0.05 if nx else (0.012 if b==33 else F))
# two bars of breath: the same music behind a door, which opens; then nothing for a moment
T=50*B; y=E[int(28.8*SR):int(32.0*SR)].copy(); cut=[230,380,700,1500,3600,9000]; L=[sosfiltfilt(butter(3,c,'low',fs=SR,output='sos'),y,axis=0) for c in cut]; t=tm(3.2)[:len(y)]; pos=np.interp(t,[0,1.5,2.3,2.8,3.08,3.2],[0,0.8,2.0,3.3,5,5]); o=np.zeros_like(y)
for k in range(len(cut)): o+=L[k]*np.clip(1-np.abs(pos-k),0,1)[:,None]
g=np.interp(t,[0,0.02,1.6,2.9,3.10,3.13,3.2],[0,db(-4),db(-6),db(-4),db(-2),0,0]); put(song,o*g[:,None],T)
# ---- places the sounds are heard in
def ir(d,tau,lo=180,hi=7500,pre=0.0): t=tm(d); y=np.stack([rng.standard_normal(len(t)) for _ in 'lr'],1)*np.exp(-t/tau)[:,None]; y=flt(flt(y,'high',lo,2),'low',hi,2); y/=np.sqrt((y**2).sum(0)); return np.concatenate([np.zeros((int(pre*SR),2)),y])
def verb(x,h): return np.stack([fftconvolve(x[:,c],h[:,c]) for c in (0,1)],1)
# ---- the picture, from the first shot to the last
rise(2.45,3.2,-13); both(boom(95,38,0.55),3.2,-9); both(stone(0.6),3.2,-13); both(stone(0.3,500),4.8,-20)
for k,t in enumerate([6.4,7.2,8.0,8.8]): both(crack(1.6),t,-9+k*0.6,[-.4,.5,-.2,.3][k]); both(stone(0.35,700),t,-15); 
both(boom(110,42,0.4),6.4,-11)
for i in range(46): u=rng.random()**0.45; both(crack(0.3+0.6*rng.random()),7.0+2.55*u,-25+9*u,rng.uniform(-.8,.8))
rise(8.7,9.58,-12,120,3000)
both(boom(150,31,1.2,2.4),9.6,-4.5); both(flt(noise(2.6),'low',2600)*np.exp(-tm(2.6)/0.42)*0.4,9.6,-9); fall(9.6,2.2,-13)
for i in range(190): u=rng.random()**1.7; both(tick(rng.uniform(500,3400),rng.uniform(.002,.008)),9.66+2.7*u,-27-6*u+rng.uniform(-3,2),rng.uniform(-1,1))
rise(12.1,12.78,-10,200,9000)
for k,t in enumerate([12.8,13.0,13.2,13.4]): both(boom(130,[41,43,46,50][k],0.42,2.2),t,-6.5); both(metal([190,212,232,262][k],0.30),t,-15,[-.35,.35,-.35,.35][k]); both(flt(noise(0.7),'high',5200)*np.exp(-tm(0.7)/0.16)*0.3,t,-18,[-.4,.4,-.4,.4][k])
both(air(0.5,lambda u:900*(5**u),0.6,lambda u:np.sin(np.pi*u)),13.55,-20,np.linspace(-.8,.8,int(0.5*SR)))
for t,s in ((14.4,1),(15.2,-1)): whip(t,-15,0.4,s); both(boom(100,48,0.25),t,-12)
HERO=[l.split('|') for l in open(R+'/data/heroes.txt',encoding='utf-8') if l.strip()]
for k,h in enumerate(HERO):
    T=16+B*k; n=float(h[5]); whip(T,-14.5,0.46,1 if k%2==0 else -1); both(boom(120,46,0.26,2.),T+0.05,-9.5); both(metal(330+17*k,0.10),T+0.05,-21)
    m=int(np.ceil(n)); [both(tick(1900+260*(k%4)+rng.uniform(-60,60),0.0030),T+0.04+j*1.48/n,-25.5-(3 if n>40 else 0),0.45+0.2*np.sin(j)) for j in range(m) if j/n<0.99]; both(stone(0.05,900),T+1.36,-17,-0.6)
T=32.; whip(T,-14.5); both(boom(100,44,0.3),T+0.02,-11); [both(stone(0.03,800),T+0.10+j*0.42/31,-19,-0.45) for j in range(31)]; [both(tick(1500+90*j,0.006),T+0.10+j*0.42/8,-19,0.45) for j in range(8)]; both(boom(90,46,0.3),T+B,-11.5); whip(T+B,-18,0.4,-1); whip(T+3.2,-14.5)
# every case, a grain each (one in forty is heard)
T=35.2; X=np.linspace(0,1,2000); C=0.42*X+0.58*X**3; both(boom(90,40,0.5),T,-12)
for u in np.sort(rng.random(1500)): x=np.interp(u,C,X); both(tick(900*(5.2**x)*rng.uniform(.8,1.25),0.0028),T+6.2*x,-30+4*x,rng.uniform(-1,1),-8)
rise(39.7,41.45,-9,150,8000)
T=41.6; both(boom(150,36.7,1.0,2.0),T,-5); both(glass(1174.7,1.5),T+0.01,-14,0.1,-5); both(glass(880.,1.1),T+0.02,-19,-0.3,-5); both(air(3.0,lambda u:7800+900*np.sin(21*u),0.35,lambda u:(0.6+0.4*np.sin(37*u))*np.exp(-1.6*u)),T,-28); rise(43.9,44.78,-10,250,6500)
T=44.8; both(boom(130,40,0.7,2.),T,-7); [both(tick(420*(2**(j/14)),0.009),T+0.05+0.016*j,-25,rng.uniform(-.7,.7)) for j in range(50)]
for a,g,s in ((45.75,-15,1),(46.9,-15,-1),(48.1,-14,1)): whip(a,g,0.8,s)
rise(48.7,49.57,-11,200,7000)
T=49.6; both(boom(160,38,0.8,2.4),T,-5); [both(key(),T+0.05+0.0055*j+rng.uniform(0,.004),-21,rng.uniform(-.8,.8)) for j in range(50)]; both(boom(110,45,0.35,2.),T+4.02,-8); both(metal(262,0.3),T+4.02,-17); rise(T+4.15,T+4.79,-11)
NEW=[54.4+3.2*i for i in range(9)]
for i,T in enumerate(NEW[:8]):
    if i: whip(T,-14.5,0.46,1 if i%2 else -1)
    both(boom(135,42,0.4,2.),T+0.01,-7.5 if i==0 else -9.5)
T=NEW[0]
for k in range(1,4): t=tm(0.09); both(np.sign(np.sin(2*np.pi*(700*2**k)*t))*np.exp(-t/0.02)*0.5,T+0.4*k,-21); both(crack(0.5),T+0.4*k,-16)
both(air(0.8,lambda u:900*(4**u),0.7,lambda u:np.sin(np.pi*u)),T+1.6,-20,np.linspace(-.8,.8,int(0.8*SR))); both(air(0.7,lambda u:900*(4**u),0.7,lambda u:np.sin(np.pi*u)),T+2.3,-20,np.linspace(.8,-.8,int(0.7*SR)))
T=NEW[1]
for n,f,g in ((24,620,-21),(60,2300,-23)): [both(tick(f,0.006 if n==24 else 0.003),T+0.12+j/(n-1),g,-0.7+1.4*j/n) for j in range(n)]; [both(tick(f*1.5,0.004),T+1.64+1.2*j/(n-1),g-3,-0.7+1.4*j/n) for j in range(n)]
T=NEW[2]; [(both(key(),T+a,-11),both(crack(0.6),T+a+0.045,-17)) for a in (0.02,.8,1.6,2.0,2.4,2.8)]
T=NEW[3]; both(air(0.4,lambda u:350*(6**np.sin(np.pi*u)),0.7,lambda u:np.sin(np.pi*u)),T+0.40,-15); both(metal(520,0.12),T+0.92,-19); both(crack(1.2),T+1.2,-9); both(stone(0.25,1400),T+1.2,-15); both(air(0.6,lambda u:1500*(4**u),0.6,lambda u:np.sin(np.pi*u)),T+1.95,-15,np.linspace(-.9,.9,int(0.6*SR)))
T=NEW[4]; both(metal(392,0.28),T+0.40,-13,0.5); both(boom(110,55,0.15),T+0.40,-13); both(air(0.45,lambda u:700*(3**u),0.7,lambda u:np.sin(np.pi*u)),T+0.80,-18,np.linspace(-.9,-.2,int(0.45*SR))); [both(key(),T+a,-14) for a in (1.6,2.0,2.4,2.8)]
T=NEW[6]; [both(glass(f,0.35),T+0.10+0.17*i+0.24,-19,-0.5+0.5*(i%3)) for i,f in enumerate([587.3,659.3,880.,1174.7,1318.5,1760.,1174.7,1760.,2349.3])]
T=NEW[7]; [both(key(),T+0.10+2.30*(ix*0.8+iy)/14.+0.03,-20,(ix-5)/6.) for iy in range(7) for ix in range(11)]; [both(key(),T+2.80+0.003*j,-14,rng.uniform(-.8,.8)) for j in range(5)]
# somebody speaks (a voice through a chord), and the song steps back for it, as the program does it
T=NEW[5]; duck=np.ones(N+4*SR)
def speak(txt,d,name):
    p=R+f'/audio/{name}.wav'
    for s in range(120,420,10):
        subprocess.run(['espeak-ng','-v','en-us','-s',str(s),'-p','35','-w',p,txt],check=True); x,r=sf.read(p); x=x[np.abs(x).cumsum()>1e-3*np.abs(x).sum()]; k=np.nonzero(np.abs(x)>0.02*np.abs(x).max())[0]; x=x[k[0]:k[-1]]
        if len(x)/r<=d: break
    return resample_poly(x,SR//50,r//50) if r%50==0 else np.interp(np.arange(int(len(x)/r*SR))/SR,np.arange(len(x))/r,x)
def vocode(x):
    n=len(x); t=np.arange(n)/SR; car=sum(a*(2*((f*t*(1+0.0008*np.sin(5*t)))%1)-1) for f,a in ((73.4,1),(146.8,1),(147.4,.8),(220.,.7),(293.7,.6)))+0.25*rng.standard_normal(n); ed=np.geomspace(130,7800,27); o=np.zeros(n); lp=butter(2,38,'low',fs=SR,output='sos')
    for a,b in zip(ed[:-1],ed[1:]): s=butter(2,(a,b),'band',fs=SR,output='sos'); e=np.maximum(sosfiltfilt(lp,np.abs(sosfilt(s,x))),0); c=sosfilt(s,car); o+=c*e/(np.sqrt((c**2).mean())+1e-9)
    o=o/np.abs(o).max(); h=flt(x,'high',4200); return np.tanh(1.8*(o+0.35*h/np.abs(h).max()+0.30*x/np.abs(x).max()))/np.tanh(1.8)
for a,b,w,nm in ((0.644,1.446,'Somebody speaks.','v1'),(1.951,2.782,'The music waits.','v2')):
    x=vocode(speak(w,b-a+0.02,nm)); both(x,T+a+0.02,-3.5,0,-13); i0,i1=int((T+a-0.09)*SR),int((T+b+0.16)*SR); q=np.ones(i1-i0)*db(-13); k=int(0.09*SR); j=int(0.18*SR); q[:k]=np.geomspace(1,db(-13),k); q[-j:]=np.geomspace(db(-13),1,j); duck[i0:i1]=np.minimum(duck[i0:i1],q)
# the app, in the quiet; then the name
T=80.; both(boom(90,40,0.6),T,-12); both(glass(587.3,0.5),T+1.58,-25); rise(82.2,83.08,-14,300,9000)
hit=E[int(32.0*SR):int(33.2*SR)].copy(); hit*=np.minimum(1,np.exp(-(tm(1.2)[:len(hit)]-0.35)/0.18))[:,None]; hh=flt(hit,'high',110,2)
sw=verb(hh[:int(.5*SR)],ir(2.3,0.55,200,9000)); sw=sw[::-1]; sw/=np.abs(sw).max(); sw=sw[-int(2.4*SR):]; sw[-int(.05*SR):]*=np.linspace(1,0,int(.05*SR))[:,None]; put(fx,sw,83.2-0.055-len(sw)/SR,-10)
T=83.2; both(boom(170,36.7,2.0,2.6),T,-2.5,0,-16); both(metal(147,0.9),T,-14,0,-8); fall(T,1.6,-13)
t=tm(0.72); roll=flt(noise(0.72),'band',(700,2600),2)*(0.55+0.45*np.sin(2*np.pi*(34*t-14*t*t)))*np.interp(t,[0,.12,.6,.72],[0,1,.45,0]); both(roll/np.abs(roll).max(),T+0.08,-21,np.linspace(.9,.35,len(roll)))
[both(glass(1174.7*r,0.5),T+a,g,.35) for a,r,g in ((.60,1,-22),(.80,1.004,-26),(.96,1.002,-30))]; both(glass(587.3,1.3),T+0.42,-22,-.1,-3); both(glass(880.,1.2),T+0.44,-26,.2,-3)
# the end: the last sound goes on, alone, for as long as the picture needs to go
lng=verb(hh,ir(10.5,1.75,140,5200,0.02)); lng/=np.abs(lng).max(); put(fx,lng,T,-7.5)
t=tm(11.); pad=np.zeros((len(t),2))
for f,a in ((73.42,1.),(110.,.8),(146.83,.75),(220.,.5),(293.66,.36),(329.63,.22),(440.,.16)):
    for c in (0,1):
        for dt in (-.0016,.0011,.0004): ph=rng.uniform(0,6.28); pad[:,c]+=a*np.sin(2*np.pi*f*(1+dt*(1 if c else -1))*t+ph+0.6*np.sin(2*np.pi*0.11*t+ph))*np.exp(-t*(f/900.))
env=np.interp(t,[0,.05,1.6,3.2,6.5,10.4,11],[0,.25,.75,1,.62,.0,0])**1.25; pad=pad*env[:,None]; pad/=np.abs(pad).max(); put(fx,pad,T,-15.5)
# ---- together
wetv=verb(wet[:N],ir(1.4,0.28,250,8500,0.012)); m=song[:N]*duck[:N,None]*db(3.0)+fx[:N]*db(1.5)+wetv[:N]*db(5.0); m=flt(m,'high',24,2)
low=flt(m.mean(1),'low',95,2)[:,None]; m=m-flt(m,'low',95,2)+low      # (the bass in the middle)
m=np.tanh(m*0.92)/0.92
def limit(x,ceil=db(-1.4),look=0.004,rel=0.09):
    up=np.max(np.abs(resample_poly(x,4,1,axis=0)).reshape(-1,4,2),axis=(1,2))[:len(x)]; need=np.minimum(1,ceil/np.maximum(up,1e-9)); L=int(look*SR)
    from scipy.ndimage import minimum_filter1d,uniform_filter1d
    q=minimum_filter1d(need,2*L+1); g=np.empty_like(q); c=np.exp(-1/(rel*SR)); v=1.
    for i,z in enumerate(q.tolist()): v=z if z<v else 1-(1-v)*c if 1-(1-v)*c<z else z; g[i]=v
    return x*uniform_filter1d(g,L)[:,None]
gain=float(sys.argv[1]) if len(sys.argv)>1 else 3.0
m=limit(m*db(gain)); fo=int(0.9*SR); m[-fo:]*=np.linspace(1,0,fo)[:,None]**2; m[-int(.25*SR):]=0
sf.write(R+'/audio/film.wav',m,SR,subtype='PCM_24')
e=np.sqrt((m**2).mean(1)); h=int(0.2*SR); Q=[20*np.log10(max(1e-5,np.sqrt((e[i*h:(i+1)*h]**2).mean()))) for i in range(int(LEN/0.2))]
if len(sys.argv)>2:
    for b in range(59): print(f"{b:2d} {b*B:5.1f} "+' '.join(f'{q:6.1f}' for q in Q[b*8:b*8+8]))
