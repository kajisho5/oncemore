"""Trial: an H.264 stream of frames (frame_mbs_only_flag 1) written anew as one that may hold fields, every
picture still a frame. From ITU-T H.264 7.3.2.1.1 (SPS), 7.3.2.2 (PPS), 7.3.3 (slice header), E.1.1 (VUI)."""
import re

class R:
    def __init__(s, data): s.v = int.from_bytes(data, "big"); s.n = len(data) * 8; s.p = 0
    def u(s, n):
        x = s.v >> (s.n - s.p - n) & ((1 << n) - 1); s.p += n; return x
    def ue(s):
        z = 0
        while not s.u(1):
            z += 1
            if z > 32 or s.p > s.n: raise ValueError("bad exp-Golomb code")
        return (1 << z) - 1 + (s.u(z) if z else 0)
    def se(s):
        k = s.ue(); return (k + 1) // 2 if k & 1 else -(k // 2)

class W:
    def __init__(s): s.v = 0; s.n = 0
    def u(s, x, n): s.v = s.v << n | x; s.n += n
    def ue(s, x):
        k = (x + 1).bit_length(); s.u(x + 1, 2 * k - 1)
    def take(s, r, a, b):                       # the bits a..b of r as they are
        p, r.p = r.p, a; s.u(r.u(b - a), b - a) if b > a else None; r.p = p
    def trail(s):
        s.u(1, 1); s.u(0, -s.n % 8)
    def bytes(s): assert s.n % 8 == 0; return s.v.to_bytes(s.n // 8, "big")

unesc = lambda d: d.replace(b"\0\0\3", b"\0\0")
esc = lambda d: re.sub(rb"\x00\x00(?=[\x00-\x03])", b"\0\0\3", d)
HIGH = (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135)

def sps(nal):
    """(new NAL, what a slice header needs of it)"""
    r, w, i = R(unesc(nal[1:])), W(), {}
    profile = r.u(8); r.u(8); i["level"] = r.u(8); i["id"] = r.ue(); chroma = 1
    if profile in HIGH:
        chroma = r.ue()
        if chroma != 1: raise ValueError("not 4:2:0")
        r.ue(); r.ue(); r.u(1)
        if r.u(1):
            for k in range(8):
                if r.u(1):
                    last = nxt = 8
                    for _ in range(16 if k < 6 else 64):
                        if nxt: nxt = (last + r.se()) % 256
                        last = nxt or last
    i["fn"] = r.ue() + 4; i["poc"] = r.ue(); i["always0"] = 0
    if i["poc"] == 0: i["lsb"] = r.ue() + 4
    elif i["poc"] == 1:
        i["always0"] = r.u(1); r.se(); r.se()
        for _ in range(r.ue()): r.se()
    r.ue(); r.u(1); r.ue()
    at = r.p; h = r.ue() + 1; end = r.p
    if not r.u(1): return None, i                # may hold fields already
    if h % 2: raise ValueError("an odd number of macroblock rows")
    if i["level"] > 41: raise ValueError("level above 4.1")
    if not r.u(1): raise ValueError("direct_8x8_inference_flag is 0")
    w.take(r, 0, at); w.ue(h // 2 - 1); w.u(0, 1); w.u(0, 1); w.u(1, 1)
    crop = r.u(1); w.u(crop, 1)
    if crop:
        l, rt, t, b = (r.ue() for _ in range(4))
        if t % 2 or b % 2: raise ValueError("a crop of an odd number of field lines")
        for x in (l, rt, t // 2, b // 2): w.ue(x)
    # the rest (the VUI) as it is, to the stop bit
    last = r.n - (r.v & -r.v).bit_length()
    w.take(r, r.p, last); w.trail()
    return nal[:1] + esc(w.bytes()), i

def pps(nal):
    r, i = R(unesc(nal[1:])), {}
    i["id"] = r.ue(); i["sps"] = r.ue(); i["cabac"] = r.u(1); i["bottom"] = r.u(1)
    if r.ue(): raise ValueError("slice groups")
    i["l0"], i["l1"] = r.ue() + 1, r.ue() + 1
    i["wp"] = r.u(1); i["wb"] = r.u(2); r.se(); r.se(); r.se(); i["dbf"] = r.u(1); r.u(1); i["red"] = r.u(1)
    return i

def slice_(nal, S, P):
    ref, kind = nal[0] >> 5 & 3, nal[0] & 31
    body = unesc(nal[1:]); r = R(body[:400] + b"\0" * 8)   # the header: a few bytes, a few hundred with weights
    r.ue(); st = r.ue() % 5; p = P[r.ue()]; s = S[p["sps"]]
    r.u(s["fn"]); at = r.p                                 # field_pic_flag goes here
    if kind == 5: r.ue()
    if s["poc"] == 0:
        r.u(s["lsb"])
        if p["bottom"]: r.se()
    elif s["poc"] == 1 and not s["always0"]:
        r.se()
        if p["bottom"]: r.se()
    if p["red"]: r.ue()
    if st == 1: r.u(1)
    l0, l1 = p["l0"], p["l1"]
    if st in (0, 1, 3) and r.u(1):
        l0 = r.ue() + 1
        if st == 1: l1 = r.ue() + 1
    for _ in range({0: 1, 3: 1, 1: 2}.get(st, 0)):         # ref_pic_list_modification
        if r.u(1):
            while r.ue() != 3: r.ue()
    if (p["wp"] and st in (0, 3)) or (p["wb"] == 1 and st == 1):
        r.ue(); r.ue()
        for n in (l0, l1)[:2 if st == 1 else 1]:
            for _ in range(n):
                if r.u(1): r.se(); r.se()
                if r.u(1): r.se(); r.se(); r.se(); r.se()
    if ref:
        if kind == 5: r.u(2)
        elif r.u(1):
            while (op := r.ue()):
                if op in (1, 3): r.ue()
                if op == 2: r.ue()
                if op in (3, 6): r.ue()
                if op == 4: r.ue()
    if p["cabac"] and st in (0, 1, 3): r.ue()
    r.se()
    if p["dbf"] and r.ue() != 1: r.se(); r.se()
    w = W()
    if p["cabac"]:
        w.take(r, 0, at); w.u(0, 1); w.take(r, at, r.p)
        data = body[(r.p + 7) // 8:]
        k = -w.n % 8; w.u((1 << k) - 1, k)                 # cabac_alignment_one_bit
        return nal[:1] + esc(w.bytes() + data)
    f = R(body.rstrip(b"\0")); last = f.n - (f.v & -f.v).bit_length()
    w.take(f, 0, at); w.u(0, 1); w.take(f, at, last); w.trail()
    return nal[:1] + esc(w.bytes())

def convert(data):
    out, S, P = [], {}, {}
    for nal in re.split(rb"\x00\x00\x00?\x01", data)[1:]:
        t = nal[0] & 31
        if t == 7:
            new, i = sps(nal); S[i["id"]] = i
            if new is None: raise ValueError("may hold fields already")
            nal = new
        elif t == 8: i = pps(nal); P[i["id"]] = i
        elif t in (1, 5): nal = slice_(nal, S, P)
        elif t in (2, 3, 4): raise ValueError("data partitions")
        out.append(b"\0\0\0\1" + nal)
    return b"".join(out)
