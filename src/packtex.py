# packs a surface's pictures (CC0, ambientcg.com) into one file of 8 bytes a point: slope x, slope y (128 = flat), roughness, height or mask, r g b, spare
import numpy as np, sys, os
from PIL import Image
S=[('Fingerprints009','Opacity'),('Scratches003','Opacity'),('Metal009','Displacement'),('Concrete030','Displacement'),('Rust005','Displacement'),('SurfaceImperfections003','Opacity'),('SurfaceImperfections013','Opacity')]
sheet=Image.new('RGB',(256*5,256*len(S)))
for j,(n,h) in enumerate(S):
    g=lambda k,m: (Image.open(f'{n}/{n}_1K-JPG_{k}.jpg').convert(m) if os.path.exists(f'{n}/{n}_1K-JPG_{k}.jpg') else None)
    c=g('Color','RGB'); nr=g('NormalGL','RGB'); r=g('Roughness','L'); m=g(h,'L')
    s=1024; z=lambda i: np.asarray(i.resize((s,s),Image.LANCZOS)) if i is not None and i.size!=(s,s) else (np.asarray(i) if i is not None else None)
    c,nr,r,m=map(z,(c,nr,r,m)); o=np.zeros((s,s,8),np.uint8)
    o[...,0:2]=nr[...,0:2]; o[...,2]=r if r is not None else 128; o[...,3]=m; o[...,4:7]=c
    o.tofile(f'{n}.bin')
    nn=nr[...,:2].astype(float)-128
    print(n,'slope rms',np.sqrt((nn**2).mean())/127,'rough',None if r is None else (r.mean(),r.std(),np.percentile(r,[1,50,99])),'mask',m.mean(),m.std(),np.percentile(m,[1,50,99]),'colour',c.reshape(-1,3).mean(0))
    for i,p in enumerate((c,nr,r,m)):
        if p is not None: sheet.paste(Image.fromarray(p).convert('RGB').resize((256,256)),(256*i,256*j))
sheet.save('sheet.jpg',quality=88)
