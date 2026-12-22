from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont as inst
R='/tmp/claude-0/s/917731324191/scratchpad/pv4/'; N=R+'node_modules/'
def sv(src,out,ax=None):
    f=TTFont(N+src); f.flavor=None
    if ax: f=inst(f,ax,inplace=False)
    for r in f['name'].names:
        if r.nameID in (1,16): r.string=out
        if r.nameID in (4,6): r.string=out
    f.save(R+'menus/fonts/'+out+'.ttf')
V='@fontsource-variable/'
sv(V+'archivo/files/archivo-latin-standard-normal.woff2','ArcX',{'wght':900,'wdth':125}); sv(V+'archivo/files/archivo-latin-standard-normal.woff2','ArcM',{'wght':560,'wdth':112}); sv(V+'archivo/files/archivo-latin-standard-normal.woff2','ArcC',{'wght':800,'wdth':62})
sv(V+'playfair-display/files/playfair-display-latin-wght-normal.woff2','Play',{'wght':560}); sv(V+'playfair-display/files/playfair-display-latin-wght-italic.woff2','PlayI',{'wght':480})
sv(V+'cormorant/files/cormorant-latin-wght-normal.woff2','Corm',{'wght':600}); sv(V+'cormorant/files/cormorant-latin-wght-italic.woff2','CormI',{'wght':560})
sv(V+'fraunces/files/fraunces-latin-wght-normal.woff2','Frau',{'wght':640}); sv(V+'syne/files/syne-latin-wght-normal.woff2','Syne',{'wght':800})
for a,b in (('great-vibes','Vibes'),('bebas-neue','Bebas'),('italiana','Ital')): sv(f'@fontsource/{a}/files/{a}-latin-400-normal.woff2',b)
