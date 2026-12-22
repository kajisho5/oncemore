"""Outlines for the film: static instances with overlaps removed, as plain text the Rust renderer reads."""
import sys, os, string
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.recordingPen import DecomposingRecordingPen
import uharfbuzz as hb
R = 'node_modules/@fontsource-variable/'
SRC = {'any': R+'anybody/files/anybody-latin-standard-normal.woff2', 'arc': R+'archivo/files/archivo-latin-standard-normal.woff2',
       'mono': R+'jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2'}
CH = string.ascii_letters + string.digits + " .,:;!?+-×%/&()'\"=<>_#@→·—–[]{}*"
JOBS = [('any', f'any{w}', {'wdth': w, 'wght': 900}) for w in range(50, 151, 10)] + \
       [('arc', 'arcx', {'wdth': 125, 'wght': 900}), ('arc', 'arcxb', {'wdth': 125, 'wght': 700}), ('arc', 'arcxm', {'wdth': 125, 'wght': 500}),
        ('arc', 'arc', {'wdth': 100, 'wght': 800}), ('arc', 'arcc', {'wdth': 62, 'wght': 800}),
        ('mono', 'mono', {'wght': 500}), ('mono', 'monob', {'wght': 800})]
def one(job):
    src, name, loc = job
    f = instancer.instantiateVariableFont(TTFont(SRC[src]), loc, overlap=instancer.OverlapMode.REMOVE)
    f.flavor = None; tmp = f'fonts/{name}.ttf'; f.save(tmp)
    cm, gs, em = f.getBestCmap(), f.getGlyphSet(), f['head'].unitsPerEm
    os2 = f['OS/2']; out = [f"em {em} {getattr(os2,'sCapHeight',700)} {getattr(os2,'sxHeight',500)}"]
    have = [c for c in CH if ord(c) in cm]
    for c in have:
        g = cm[ord(c)]; pen = DecomposingRecordingPen(gs); gs[g].draw(pen)
        cs, cur, p = [], None, None
        for op, a in pen.value:
            if op == 'moveTo': cur = [('M', a[0])]; p = a[0]
            elif op == 'lineTo': cur.append(('L', a[0])); p = a[0]
            elif op == 'qCurveTo':
                pts = list(a)
                if pts[-1] is None:                      # a contour of off-curve points only
                    q = pts[:-1]; st = ((q[-1][0]+q[0][0])/2, (q[-1][1]+q[0][1])/2); cur = [('M', st)]; p = st; pts = q + [st]
                for i in range(len(pts)-1):
                    c1 = pts[i]; e = pts[i+1] if i == len(pts)-2 else ((pts[i][0]+pts[i+1][0])/2, (pts[i][1]+pts[i+1][1])/2)
                    cur.append(('Q', c1, e)); p = e
                if len(pts) == 1: cur.append(('L', pts[0]))
            elif op == 'curveTo': cur.append(('C',)+a)
            elif op in ('closePath', 'endPath'): cs.append(cur)
        out.append(f"g {ord(c)} {gs[g].width} {len(cs)}")
        for k in cs: out.append(' '.join(x[0]+' '+' '.join(f'{v:.1f}' for pt in x[1:] for v in pt) for x in k))
    blob = hb.Blob.from_file_path(tmp); font = hb.Font(hb.Face(blob)); n = 0
    adv = {}
    def width(s):
        b = hb.Buffer(); b.add_str(s); b.guess_segment_properties(); hb.shape(font, b, {'kern': True, 'liga': False, 'calt': False}); return b.glyph_positions[0].x_advance
    for a in have:
        w = width(a)
        for b in have:
            k = width(a+b)-w
            if k: out.append(f"k {ord(a)} {ord(b)} {k}"); n += 1
    open(f'fonts/{name}.txt', 'w').write('\n'.join(out)+'\n'); os.remove(tmp)
    return name, len(have), n
from multiprocessing import get_context
with get_context('fork').Pool(3) as p:
    for r in p.imap(one, JOBS): print(*r)
