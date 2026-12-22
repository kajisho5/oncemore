# the song, cut to the film: bars of 1.6 s. The first 32 are taken from b.wav in another order; from bar 33 on it is
# the song's own continuation (ext.wav, made from b.wav at 60.8 s): two bars of rise, the new drop of 12 bars, four
# more, and the last hit with its tail over the end card, in one piece.
import numpy as np, soundfile as sf
R='/tmp/claude-0/s/917731324191/scratchpad/pv4'; B=1.6; LEN=52*B
A,sr=sf.read(R+'/audio/suno/b.wav',always_2d=True); E,sr2=sf.read(R+'/audio/suno/dl/ext.wav',always_2d=True); assert sr==sr2
o=np.zeros((int((LEN+1)*sr),2))
# (to bar, file, from second, seconds): each piece starts a little early and ends a little late, and crosses the next one with equal power
P=[(1,A,0.0,6.4),(5,A,6.4,1.6),(6,A,11.2,1.6),(7,A,38.4,12.8),(15,A,19.2,19.2),(27,A,51.2,6.4),(31,A,59.2,3.2),(33,E,3.2,32.4)]
F=0.006
def put(bar,x,s,d,fi=F,fo=F):
    a=int(round((s-fi)*sr)); n=int(round((d+fi+fo)*sr)); a0=max(a,0); y=x[a0:a+n].copy(); at=int(round(((bar-1)*B-fi)*sr))+(a0-a)
    i=int(2*fi*sr); j=int(2*fo*sr)
    if at>0: y[:i]*=np.sin(np.linspace(0,np.pi/2,i))[:,None]
    if len(y)>j: y[-j:]*=np.cos(np.linspace(0,np.pi/2,j))[:,None]
    at=max(at,0); e=min(len(o),at+len(y)); o[at:e]+=y[:e-at]
for k,p in enumerate(P):
    nx=P[k+1][0] in (6,33) if k+1<len(P) else False      # (where two pieces of held sound meet)
    put(*p,fi=0.05 if p[0] in (6,33) else F,fo=0.05 if nx else (0.6 if k+1==len(P) else F))
sf.write(R+'/audio/song_cut.wav',o[:int(LEN*sr)],sr,subtype='PCM_24')
e=np.sqrt((o[:int(LEN*sr)]**2).mean(1)); h=int(0.2*sr); L=[20*np.log10(max(1e-5,np.sqrt((e[i*h:(i+1)*h]**2).mean()))) for i in range(int(LEN/0.2))]
for b in range(52): print(f"{b+1:2d} "+' '.join(f'{q:6.1f}' for q in L[b*8:b*8+8]))
