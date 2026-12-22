import json,subprocess,sys,concurrent.futures as cf,io,urllib.request
from PIL import Image, ImageDraw
d=json.load(open('studio.json'))
ids=[k for k in d if k.startswith(('ferndale_studio','monochrome_studio','wooden_studio','studio_small','photo_studio_01','studio_kontrast','cyclorama','pav_studio'))]
ids.sort()
def g(k):
    u=d[k]['thumbnail_url'].split('?')[0]+'?width=400&height=200'
    r=urllib.request.Request(u,headers={'User-Agent':'generic-client/1.0'})
    return k,Image.open(io.BytesIO(urllib.request.urlopen(r,timeout=25).read())).convert('RGB').resize((400,200))
with cf.ThreadPoolExecutor(8) as p: im=list(p.map(g,ids))
c=6; o=Image.new('RGB',(400*c,200*((len(im)+c-1)//c)))
q=ImageDraw.Draw(o)
for i,(k,m) in enumerate(im):
    o.paste(m,(400*(i%c),200*(i//c))); q.text((400*(i%c)+6,200*(i//c)+4),k,fill=(255,220,0))
o.save('thumbs.jpg',quality=85); print(len(im))
