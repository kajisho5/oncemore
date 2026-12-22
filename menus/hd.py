# the menus at Blu-ray size, drawn by oncemore itself
import sys,os,shutil
sys.path.insert(0,'/home/user/oncemore-r11')
from oncemore import project as P, bdmenu, menu as M, tools
R='/tmp/claude-0/s/917731324191/scratchpad/pv4/menus'
p=P.load_project(R+'/p')
from oncemore import encode
probe=[f for n,f in list(vars(encode).items())+list(vars(tools).items()) if n=='probe'][0]
import inspect
hp=bdmenu.hd_project(p,probe)
which=sys.argv[1:] or [m.id for m in hp.menus]
os.makedirs(R+'/work',exist_ok=True); os.makedirs(R+'/out',exist_ok=True)
cls=[c for n,c in vars(M).items() if inspect.isclass(c) and hasattr(c,'preview')][0]
b=cls(hp,R+'/work')
for m in hp.menus:
    if m.id in which: r=b.preview(m,f'{R}/out/{m.id}.png'); print(m.id,r['size'])
