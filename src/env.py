import sys, numpy as np, soundfile as sf
x, sr = sf.read(sys.argv[1]); m = x.mean(1)
print(sr, x.shape, 'peak', abs(x).max())
from scipy.signal import butter, sosfilt
lo = sosfilt(butter(4, 150, 'low', fs=sr, output='sos'), m); hi = sosfilt(butter(4, 5000, 'high', fs=sr, output='sos'), m)
b = 0.4; n = int(len(m)/sr/b)
print('beat  time   rms   low   high')
for i in range(n):
    s = slice(int(i*b*sr), int((i+1)*b*sr)); r = lambda y: 20*np.log10(np.sqrt((y[s]**2).mean())+1e-9)
    print(f"{i//4+1:3}.{i%4+1} {i*b:6.1f} {r(m):6.1f} {r(lo):6.1f} {r(hi):6.1f} " + '#'*max(0, int((r(m)+40)/1.2)))
