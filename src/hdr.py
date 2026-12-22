# reads a Radiance picture (.hdr, run-length coded) and writes it as plain numbers at half its size: width, height (u32), then r g b (f32), from the zenith down
import numpy as np, sys
def read(p):
    b=open(p,'rb').read(); i=b.index(b'\n\n')+2; j=b.index(b'\n',i); h,w=int(b[i:j].split()[1]),int(b[i:j].split()[3]); d=np.frombuffer(b,np.uint8,offset=j+1); o=np.zeros((h,w,4),np.uint8); k=0
    for y in range(h):
        assert d[k]==2 and d[k+1]==2 and (int(d[k+2])<<8|int(d[k+3]))==w; k+=4
        for c in range(4):
            x=0
            while x<w:
                n=int(d[k]); k+=1
                if n>128: n-=128; o[y,x:x+n,c]=d[k]; k+=1
                else: o[y,x:x+n,c]=d[k:k+n]; k+=n
                x+=n
    e=o[...,3].astype(np.int32); f=np.where(e>0,np.ldexp(1.0,e-136),0.)[...,None]; return (o[...,:3]*f).astype(np.float32)
if __name__=='__main__':
    from PIL import Image
    for n in sys.argv[1:]:
        a=read(f'hdri/{n}.hdr'); a=(a[0::2,0::2]+a[1::2,0::2]+a[0::2,1::2]+a[1::2,1::2])/4; h,w,_=a.shape
        lum=a@np.array([.2126,.7152,.0722]); th=(np.arange(h)+.5)/h*np.pi; mean=(lum*np.sin(th)[:,None]).sum()/(np.sin(th).sum()*w)
        print(n,a.shape,'mean',mean,'max',lum.max(),'99%',np.percentile(lum,99),'median',np.median(lum))
        with open(f'hdri/{n}.bin','wb') as f: np.array([w,h],np.uint32).tofile(f); (a/mean).astype(np.float32).tofile(f)
        x=np.clip(a/mean*0.35,0,None); x=(x*(2.51*x+.03))/(x*(2.43*x+.59)+.14); Image.fromarray((np.clip(x,0,1)**(1/2.2)*255).astype(np.uint8)).save(f'hdri/{n}.jpg',quality=88)
