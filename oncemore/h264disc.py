"""A copied H.264 picture made a Blu-ray's own, without encoding it again
(DECISIONS §478).

A camera's or an editor's H.264 has the pictures a Blu-ray wants and not all
it says about them. A 29.97p or 25p picture is on a Blu-ray as 1080i: a
stream that may hold fields, each of whose pictures is a whole frame; and a
Blu-ray's stream says when each picture is decoded and shown, and how fast it
is read (its HRD). Both are in the stream's headers. They are written anew
here as the BDAV stream goes by, and the pictures, macroblock for macroblock,
stay as they are.

From ITU-T H.264: 7.3.2.1.1 (the sequence parameter set), 7.3.2.2 (the
picture's), 7.3.3 (the slice header), D.1.1 and D.1.2 (the buffering period
and the picture timing), E.1.1 and E.1.2 (VUI and HRD), C.1 (the buffer); and
from what x264 writes for a Blu-ray (its headers, read with ffmpeg's
trace_headers).
"""

import re

VIDEO_PID = 0x1011
NULL_PID = 0x1FFF
HIGH_PROFILES = (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135)
# how fast the picture is read and the buffer it is read into (bits a second,
# bits). A level 4.1 picture has four slices on a Blu-ray and an editor's has
# one: at up to 24 Mbit/s it is said to be level 4.0, which asks for none
# (the two levels differ in nothing but the rate).
RATES = {40: 24_000_000, 41: 40_000_000}
CPB = 30_000_000
FILL = 0.9                      # the buffer's part filled before the first picture


class CannotCopy(ValueError):
    """The picture is one whose headers cannot be written anew."""


class TooFast(CannotCopy):
    """The pictures come faster than the level they were to be said to be."""


class Bits:
    """Reads bits, as 7.2 has it."""

    def __init__(self, data):
        self.value, self.size, self.pos = int.from_bytes(data, "big"), len(data) * 8, 0

    def u(self, n):
        self.pos += n
        if self.pos > self.size:
            raise CannotCopy("a header is cut short")
        return self.value >> (self.size - self.pos) & ((1 << n) - 1)

    def ue(self):
        zeros = 0
        while not self.u(1):
            zeros += 1
            if zeros > 32:
                raise CannotCopy("a header cannot be read")
        return (1 << zeros) - 1 + (self.u(zeros) if zeros else 0)

    def se(self):
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)

    def end(self):
        """The place of the stop bit: the last 1."""
        return self.size - (self.value & -self.value).bit_length()


class Out:
    """Writes bits."""

    def __init__(self):
        self.value = self.size = 0

    def u(self, x, n):
        self.value = self.value << n | x
        self.size += n

    def ue(self, x):
        self.u(x + 1, 2 * (x + 1).bit_length() - 1)

    def take(self, bits, start, end):
        """The bits `start` to `end` of `bits` as they are."""
        if end > start:
            self.u(bits.value >> (bits.size - end) & ((1 << (end - start)) - 1), end - start)

    def trail(self):
        self.u(1, 1)
        self.u(0, -self.size % 8)

    def bytes(self):
        return self.value.to_bytes(self.size // 8, "big")


def unescape(nal):
    return nal.replace(b"\0\0\3", b"\0\0")


def escape(data):
    return re.sub(rb"\x00\x00(?=[\x00-\x03])", b"\0\0\3", data)


def _skip_scaling_lists(r):
    for k in range(8):
        if r.u(1):
            last = following = 8
            for _ in range(16 if k < 6 else 64):
                if following:
                    following = (last + r.se()) % 256
                last = following or last


def _skip_hrd(r):
    n = r.ue() + 1
    r.u(8)
    for _ in range(n):
        r.ue(), r.ue(), r.u(1)
    r.u(20)


def _vui(r, w, tick, level):
    """The VUI with this disc's clock and HRD, the rest of it as it is. tick:
    (num_units_in_tick, time_scale), two ticks a picture."""
    w.u(1, 1)
    old = r.u(1)
    start = r.pos
    if old:
        if r.u(1) and r.u(8) == 255:                 # aspect_ratio
            r.u(32)
        if r.u(1):                                   # overscan
            r.u(1)
        if r.u(1):                                   # video_signal_type
            r.u(4)
            if r.u(1):
                r.u(24)
        if r.u(1):                                   # chroma_loc
            r.ue(), r.ue()
        w.take(r, start, r.pos)
        if r.u(1):                                   # timing
            r.u(32), r.u(32), r.u(1)
        hrd = [r.u(1) and (_skip_hrd(r) or 1) for _ in range(2)]
        if any(hrd):
            r.u(1)
        r.u(1)                                       # pic_struct_present_flag
    else:
        w.u(0, 4)
    w.u(1, 1), w.u(tick[0], 32), w.u(tick[1], 32), w.u(1, 1)
    w.u(1, 1)                                        # the NAL HRD
    w.ue(0), w.u(0, 4), w.u(3, 4)
    w.ue(RATES[level] // 64 - 1), w.ue(CPB // 128 - 1), w.u(0, 1)
    w.u(19, 5), w.u(9, 5), w.u(6, 5), w.u(0, 5)
    w.u(0, 1), w.u(0, 1), w.u(1, 1)                  # no VCL HRD, not low delay, pic_struct
    if old:
        w.take(r, r.pos, r.end())                    # bitstream_restriction
    else:
        w.u(0, 1)


def sequence(nal, fields, tick, level):
    """(the sequence parameter set written anew, what a slice header needs of
    it). fields: the stream may hold fields."""
    r, w, info = Bits(unescape(nal[1:])), Out(), {}
    profile, flags, source = r.u(8), r.u(8), r.u(8)
    if source > 41:
        raise CannotCopy(f"level {source / 10:.1f}")
    w.u(profile, 8), w.u(flags, 8), w.u(level, 8)
    start = r.pos
    info["id"] = r.ue()
    if profile in HIGH_PROFILES:
        if r.ue() != 1:
            raise CannotCopy("not 4:2:0")
        r.ue(), r.ue(), r.u(1)
        if r.u(1):
            _skip_scaling_lists(r)
    info["frame_num"] = r.ue() + 4
    info["poc"] = r.ue()
    if info["poc"] == 0:
        info["lsb"] = r.ue() + 4
    elif info["poc"] == 1:
        info["always_zero"] = r.u(1)
        r.se(), r.se()
        for _ in range(r.ue()):
            r.se()
    r.ue(), r.u(1), r.ue()
    before_height = r.pos
    height = r.ue() + 1
    frames_only = r.u(1)
    info["add"] = bool(fields and frames_only)
    if info["add"]:
        if height % 2:
            raise CannotCopy("an odd number of macroblock rows")
        if not r.u(1):
            raise CannotCopy("direct_8x8_inference_flag is 0")
        w.take(r, start, before_height)
        w.ue(height // 2 - 1), w.u(0, 1), w.u(0, 1), w.u(1, 1)
        crop = r.u(1)
        w.u(crop, 1)
        if crop:
            left, right, top, bottom = r.ue(), r.ue(), r.ue(), r.ue()
            if top % 2 or bottom % 2:
                raise CannotCopy("a crop of an odd number of field lines")
            w.ue(left), w.ue(right), w.ue(top // 2), w.ue(bottom // 2)
    else:
        if not frames_only:
            r.u(1)
        r.u(1)
        if r.u(1):
            r.ue(), r.ue(), r.ue(), r.ue()
        w.take(r, start, r.pos)
    _vui(r, w, tick, level)
    w.trail()
    return nal[:1] + escape(w.bytes()), info


def picture_set(nal):
    """What a slice header needs of a picture parameter set."""
    r = Bits(unescape(nal[1:]))
    p = {"id": r.ue(), "sequence": r.ue(), "cabac": r.u(1), "bottom": r.u(1)}
    if r.ue():
        raise CannotCopy("slice groups")
    p["l0"], p["l1"] = r.ue() + 1, r.ue() + 1
    p["weighted"], p["weighted_b"] = r.u(1), r.u(2)
    r.se(), r.se(), r.se()
    p["deblocking"], _, p["redundant"] = r.u(1), r.u(1), r.u(1)
    return p


# a slice header is a few bytes, and a few hundred with a table of weights
HEADER = 1024


def slice_with_flag(nal, sequences, pictures):
    """The slice with field_pic_flag (0: a whole frame) in its header, which
    has it as soon as the stream may hold fields."""
    ref, kind = nal[0] >> 5 & 3, nal[0] & 31
    body = unescape(nal[1:])
    r = Bits(body[:HEADER])
    r.ue()
    st = r.ue() % 5                                  # 0 P, 1 B, 2 I, 3 SP, 4 SI
    p = pictures[r.ue()]
    s = sequences[p["sequence"]]
    r.u(s["frame_num"])
    at = r.pos
    if kind == 5:
        r.ue()
    if s["poc"] == 0:
        r.u(s["lsb"])
        if p["bottom"]:
            r.se()
    elif s["poc"] == 1 and not s["always_zero"]:
        r.se()
        if p["bottom"]:
            r.se()
    if p["cabac"]:
        if p["redundant"]:
            r.ue()
        if st == 1:
            r.u(1)
        l0, l1 = p["l0"], p["l1"]
        if st in (0, 1, 3) and r.u(1):
            l0 = r.ue() + 1
            if st == 1:
                l1 = r.ue() + 1
        for _ in range({0: 1, 3: 1, 1: 2}.get(st, 0)):
            if r.u(1):                               # ref_pic_list_modification
                while r.ue() != 3:
                    r.ue()
        if (p["weighted"] and st in (0, 3)) or (p["weighted_b"] == 1 and st == 1):
            r.ue(), r.ue()
            for n in (l0, l1)[:2 if st == 1 else 1]:
                for _ in range(n):
                    if r.u(1):
                        r.se(), r.se()
                    if r.u(1):
                        r.se(), r.se(), r.se(), r.se()
        if ref:                                      # dec_ref_pic_marking
            if kind == 5:
                r.u(2)
            elif r.u(1):
                while (op := r.ue()):
                    if op != 5:
                        r.ue()
                    if op == 3:
                        r.ue()
        if st in (0, 1, 3):
            r.ue()                                   # cabac_init_idc
        r.se()
        if st in (3, 4):
            if st == 3:
                r.u(1)
            r.se()
        if p["deblocking"] and r.ue() != 1:
            r.se(), r.se()
        w = Out()
        w.take(r, 0, at), w.u(0, 1), w.take(r, at, r.pos)
        n = -w.size % 8
        w.u((1 << n) - 1, n)                         # cabac_alignment_one_bit
        return nal[:1] + escape(w.bytes() + body[(r.pos + 7) // 8:])
    whole, w = Bits(body), Out()
    w.take(whole, 0, at), w.u(0, 1), w.take(whole, at, whole.end())
    w.trail()
    return nal[:1] + escape(w.bytes())


def sei(kind, payload):
    return b"\6" + escape(bytes([kind, len(payload)]) + payload + b"\x80")


def without_timing(nal):
    """An SEI unit without the buffering periods and picture timings in it
    (this module writes them); None when nothing is left."""
    data, i, keep = unescape(nal[1:]), 0, b""
    while i < len(data) - 1 and data[i:] != b"\x80":
        start, kind, size = i, 0, 0
        while data[i] == 255:
            kind, i = kind + 255, i + 1
        kind, i = kind + data[i], i + 1
        while data[i] == 255:
            size, i = size + 255, i + 1
        size, i = size + data[i], i + 1
        i += size
        if kind > 1:
            keep += data[start:i]
    return nal[:1] + escape(keep + b"\x80") if keep else None


UNIT = re.compile(rb"\x00\x00\x01")


def units(es):
    """The NAL units of a picture (Annex B)."""
    marks = [m.end() for m in UNIT.finditer(es)]
    return [es[a:b].rstrip(b"\0") for a, b in zip(marks, [m - 3 for m in marks[1:]] + [len(es)])]


class Pictures:
    """The pictures of one stream, written anew one after another. fps:
    (num, den); fields: the disc has them as 1080i; level: 41, or 40 (TooFast
    at the first picture that is too much for it)."""

    def __init__(self, fps, fields, level=41):
        self.fields, self.tick, self.level = fields, (fps[1], fps[0] * 2), level
        self.sequences, self.pictures = {}, {}
        self.wait = round(90000 * FILL * CPB / RATES[self.level])
        self.count = self.since = 0         # pictures, and since the last buffering period
        self.arrived = None                 # when the last one was in the buffer (s)
        self.late = 0                       # pictures not in the buffer in time

    def picture(self, es, ahead):
        """`es`: a picture with its headers; `ahead`: how long after it is
        decoded it is shown (90 kHz)."""
        try:
            return self._picture(es, ahead)
        except (KeyError, IndexError):
            raise CannotCopy("a header cannot be read") from None

    def _picture(self, es, ahead):
        head, others, slices, key, aud = [], [], [], False, b"\x09\xf0"
        for nal in units(es):
            kind = nal[0] & 31
            if kind == 7:
                new, info = sequence(nal, self.fields, self.tick, self.level)
                self.sequences[info["id"]] = info
                head += [new] if new not in head else []
                key = True
            elif kind == 8:
                p = picture_set(nal)
                self.pictures[p["id"]] = p
                head += [nal] if nal not in head else []
            elif kind == 6:
                left = without_timing(nal)
                others += [left] if left else []
            elif kind in (1, 5):
                r = Bits(unescape(nal[1:40]) + bytes(8))
                r.ue(), r.ue()
                p = self.pictures.get(r.ue())
                if p is None or p["sequence"] not in self.sequences:
                    raise CannotCopy("a picture without its parameter sets")
                slices.append(slice_with_flag(nal, self.sequences, self.pictures)
                              if self.sequences[p["sequence"]]["add"] else nal)
            elif kind in (2, 3, 4):
                raise CannotCopy("data partitions")
            elif kind == 9:
                aud = nal
            elif kind not in (10, 11, 12):
                others.append(nal)
        each = 2 * self.tick[0] / self.tick[1]       # a picture's time (s)
        if not key and self.since >= round(1 / each):
            raise CannotCopy("a group of pictures is longer than a second")
        decoded = self.count * each
        timing = Out()
        timing.u(min(self.since * 2, 1023), 10)
        timing.u(min(max(0, round(ahead / 45000 / each)), 127), 7)
        timing.u(0, 4), timing.u(0, 1)               # a whole frame, no time code
        timing.trail()
        rest = others + [sei(1, timing.bytes())] + slices
        if key:
            left = self.wait if self.arrived is None else \
                max(1, min(self.wait, int(90000 * (decoded - self.arrived))))
            first = next(iter(self.sequences.values()))["id"]
            period = Out()
            period.ue(first), period.u(left, 20), period.u(self.wait - left, 20)
            period.trail() if period.size % 8 else None
            rest.insert(0, sei(0, period.bytes()))
            self.since = 0
        new = b"".join(b"\0\0\0\1" + n for n in [aud] + head) + b"".join(b"\0\0\1" + n for n in rest)
        begins = decoded - self.wait / 90000
        start = begins if self.arrived is None else max(self.arrived, begins)
        self.arrived = start + len(new) * 8 / RATES[self.level]
        if self.arrived > decoded + 1e-9:
            if self.level < 41:
                raise TooFast("more than level 4.0 reads")
            self.late += 1
        self.count += 1
        self.since += 1
        return new


def why_not(es, fps, fields):
    """Why the headers of the stream that starts with `es` (Annex B) cannot
    be written anew; None when they can."""
    try:
        done = Pictures(fps, fields)
        done.picture(es, 0)
    except CannotCopy as e:
        return str(e)
    return None


def _packet_head(packet):
    """(the packet's adaptation field without its stuffing, its payload)."""
    how = packet[7] >> 4 & 3
    if how == 1:
        return b"", packet[8:]
    size = packet[8]
    field = packet[9:9 + size]
    if field and field[0] & 0x1F:                    # (the clock and what else is in it)
        n = 1 + (6 if field[0] & 0x10 else 0) + (6 if field[0] & 0x08 else 0)
        if field[0] & 0x07:
            raise CannotCopy("a packet of its own kind")
        field = field[:n]
    elif field and field[0]:                         # (marks without anything after them)
        field = field[:1]
    else:
        field = b""
    return field, packet[9 + size:] if how == 3 else b""


def _packet(stamp, start, counter, field, data):
    """A 192-byte packet of the video with as much of `data` as it holds;
    (the packet, how much it took)."""
    room = 184 - (len(field) + 1 if field else 0)
    part = data[:room]
    empty = room - len(part)
    if empty or field:
        if not field:                                # stuffing makes a field of its own
            field = b"" if empty == 1 else b"\0"
            empty -= 1 + len(field)
        field = bytes([len(field) + empty]) + field + b"\xff" * empty
    head = bytes([0x47, (0x40 if start else 0) | VIDEO_PID >> 8, VIDEO_PID & 0xFF,
                  (0x10 if part else 0) | (0x20 if field else 0) | counter])
    return stamp + head + field + part, len(part)


class Rewriter:
    """`through` for encode.run_ffmpeg: a BDAV stream of ffmpeg's, its null
    packets left out (as bluray.drop_nulls) and its pictures written anew.
    A picture that has grown takes a null packet's place."""

    def __init__(self, pictures):
        self.pictures, self.counter = pictures, None

    def __call__(self, src, dst, chunk=192 * 8192):
        rest, held, video = b"", [], []              # (held: packets from a picture's first on)
        while data := src.read(chunk):
            buf = rest + data
            end = len(buf) - len(buf) % 192
            for a, b, kind in _runs(buf, end):
                if kind == "n":                      # (one is enough: a picture grows by less)
                    if video:
                        held.append(buf[a:a + 192])
                elif kind == "o":
                    held.append(buf[a:b])
                else:
                    for off in range(a, b, 192):
                        if buf[off + 5] & 0x40 and video:
                            dst.write(self.done(held, video))
                            held, video = [], []
                        if video or buf[off + 5] & 0x40:
                            video.append(len(held))
                        held.append(buf[off:off + 192])
            if not video and held:
                dst.write(b"".join(held))
                held = []
            rest = buf[end:]
        dst.write(self.done(held, video) if video else b"".join(held))
        dst.write(rest)

    def done(self, held, video):
        """The packets of one picture, and those among them, written anew."""
        fields, parts = zip(*(_packet_head(held[k]) for k in video))
        pes = b"".join(parts)
        if len(pes) < 19 or pes[:3] != b"\0\0\1":
            raise CannotCopy("a picture that does not start its packet")
        if self.counter is None:
            self.counter = held[video[0]][7] & 15
        head = 9 + pes[8]
        shown = _time(pes, 9)
        decoded = _time(pes, 14) if pes[7] & 0x40 else shown
        data = self.pictures.picture(pes[head:], (shown - decoded) % (1 << 33))
        if pes[4] or pes[5]:
            size = len(data) + head - 6
            pes = pes[:4] + (size if size < 65536 else 0).to_bytes(2, "big") + pes[6:]
        data = pes[:head] + data
        out, k, at = list(held), 0, 0
        spare = iter(i for i in range(video[-1] + 1, len(held)) if _null(held[i]))
        last = video[-1]
        while at < len(data) or k < len(video):
            if k < len(video):
                slot, field = video[k], fields[k]
                if at >= len(data) and not field:
                    out[slot] = b""
                    k += 1
                    continue
            else:
                slot, field = next(spare, None), b""
            stamp = held[slot if slot is not None else last][:4]
            # (a packet with nothing but the clock has the last one's number)
            number = self.counter if at < len(data) else self.counter - 1 & 15
            packet, n = _packet(stamp, k == 0, number, field, data[at:at + 184])
            if n:
                self.counter = self.counter + 1 & 15
            if slot is None:
                out[last] += packet
            else:
                out[slot], last = packet, slot
            at += n
            k += 1
        return b"".join(x for x in out if not (len(x) == 192 and _null(x)))


# what a packet is, from the two bytes its PID is in: a null packet, one of
# the video's, another. All of a buffer's are looked at at once.
_HIGH = bytes((2 if x & 0x1F == 0x1F else 1 if x & 0x1F == 0x10 else 0) for x in range(256))
_LOW = bytes((2 if x == 0xFF else 1 if x == 0x11 else 0) for x in range(256))
_RUN = re.compile(rb"\x00+|\x01+|\x02+")


def _runs(buf, end):
    """(start, end, "v" | "n" | "o") of each run of packets of one kind."""
    n = end // 192
    kinds = (int.from_bytes(buf[5:end:192].translate(_HIGH), "big") &
             int.from_bytes(buf[6:end:192].translate(_LOW), "big")).to_bytes(n, "big")
    for m in _RUN.finditer(kinds):
        yield m.start() * 192, m.end() * 192, "ovn"[kinds[m.start()]]


def _null(packet):
    return packet[6] == 0xFF and packet[5] & 0x1F == 0x1F


def _time(pes, i):
    return (pes[i] >> 1 & 7) << 30 | (pes[i + 1] << 8 | pes[i + 2]) >> 1 << 15 | (pes[i + 3] << 8 | pes[i + 4]) >> 1
