# the pictures of what real surfaces are like (CC0, ambientcg.com): fetched, looked at side by side
import json,subprocess,sys,io,urllib.request,urllib.parse,concurrent.futures as cf
from PIL import Image, ImageDraw
H={'User-Agent':'generic-client/1.0'}
ids=sys.argv[1:]
def g(k):
    try:
        u='https://ambientcg.com/api/v2/full_json?'+urllib.parse.urlencode({'id':k,'include':'imageData,downloadData'})
        d=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=25).read())['foundAssets'][0]
        z=d['downloadFolders']['default']['downloadFiletypeCategories']['zip']['downloads']
        one=[x for x in z if x['attribute']=='1K-JPG'][0]
        im=d['previewImage']; url=im.get('512-JPG-FFFFFF') or im.get('512-PNG') or list(im.values())[0]
        p=Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(url,headers=H),timeout=25).read())).convert('RGB').resize((300,300))
        return k,one['fullDownloadPath'],one['size'],p
    except Exception as e: return k,repr(e)[:100],0,Image.new('RGB',(300,300))
with cf.ThreadPoolExecutor(6) as p: r=list(p.map(g,ids))
c=8; o=Image.new('RGB',(300*c,300*((len(r)+c-1)//c))); q=ImageDraw.Draw(o)
for i,(k,u,s,m) in enumerate(r): o.paste(m,(300*(i%c),300*(i//c))); q.text((300*(i%c)+6,300*(i//c)+4),k,fill=(255,0,0)); print(k,u,s)
o.save('tex.jpg',quality=85)
