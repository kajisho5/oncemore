"""Soft 3:2 pulldown: turn a 23.976 fps progressive MPEG-2 video stream into
one that NTSC players show at 29.97 fps, without encoding a single extra
picture.

The encoder writes the film frames as they are. This module then edits
fixed-position bits in the stream's headers, the same way film DVDs are
made:

* sequence header: frame_rate_code 1 (23.976) -> 4 (29.97)
* sequence extension: progressive_sequence 1 -> 0
* picture coding extension of every picture: progressive_frame = 1, and
  top_field_first / repeat_first_field cycling through
  (1,1) (0,0) (0,1) (1,0) in display order, so every frame shows 3, 2, 3, 2
  fields and the field parity never breaks.

Display order is taken from each picture's temporal_reference, counted from
the GOP header, so streams with B-frames are handled. No byte is inserted or
removed, so the stream stays valid and the same size.
"""

import mmap
import os

from .errors import OncemoreError

PATTERN = ((1, 1), (0, 0), (0, 1), (1, 0))      # (top_field_first, repeat_first_field)


def soft_pulldown(b):
    """Patch `b` (a bytearray or a writable mmap) in place; returns the
    number of pictures."""
    i = pictures = base = in_gop = 0
    tr = 0
    size = len(b)
    while True:
        i = b.find(b"\x00\x00\x01", i)
        if i < 0 or i + 9 > size:
            break
        code = b[i + 3]
        if code == 0xB3:                     # sequence header
            b[i + 7] = (b[i + 7] & 0xF0) | 4
        elif code == 0xB8:                   # GOP: display order starts again
            base += in_gop
            in_gop = 0
        elif code == 0x00:                   # picture header
            tr = (b[i + 4] << 2) | (b[i + 5] >> 6)
            in_gop = max(in_gop, tr + 1)
        elif code == 0xB5:
            ext = b[i + 4] >> 4
            if ext == 1:                     # sequence extension
                b[i + 5] &= 0xF7             # progressive_sequence = 0
            elif ext == 8:                   # picture coding extension
                tff, rff = PATTERN[(base + tr) % 4]
                # byte 7: top_field_first(7) ... repeat_first_field(1) chroma_420_type(0)
                b[i + 7] = (b[i + 7] & 0x7C) | (tff << 7) | (rff << 1) | 0x01
                b[i + 8] |= 0x80             # progressive_frame
                pictures += 1
        i += 4
    return pictures


def patch_file(path):
    """Apply soft pulldown to an MPEG-2 elementary stream file in place
    (memory-mapped, so a feature-length stream is not read into memory).
    An empty file has no pictures: 0, and it is left as it is (mmap cannot
    map an empty file; §401)."""
    with open(path, "r+b") as f:
        if os.fstat(f.fileno()).st_size == 0:
            return 0
        with mmap.mmap(f.fileno(), 0) as m:
            n = soft_pulldown(m)
            m.flush()
    return n


# --------------------------------------------------------------------------
# progressive pictures in an interlaced sequence (DECISIONS §196)
# --------------------------------------------------------------------------
#
# A DVD's video is an interlaced sequence: progressive_sequence 0 in every
# sequence extension, a progressive picture saying so with progressive_frame
# (as the film above). ffmpeg writes progressive_sequence 1 for a picture it
# encodes without the interlace flags (a 25p or 29.97p title, every menu),
# and the interlace flags would code the frames as fields. So the stream is
# encoded as before and only the flags change, after the fact, in the
# program stream: progressive_sequence 1 -> 0, and in each picture coding
# extension top_field_first 0 -> 1 (with progressive_sequence 1 it must be 0
# for a picture shown once; with 0 it says which of the frame's two fields
# goes first). progressive_frame stays 1 and repeat_first_field 0. A stream
# whose first sequence extension already says 0 (interlaced, film) is left
# as it is. Nothing else in the picture changes, not a bit of what is coded.

_WINDOW = 12            # bytes kept between payloads: a start code and the 9 after it


def progressive_program_stream(path):
    """Make the MPEG-2 video of the program stream `path` an interlaced
    sequence of progressive pictures, in place; returns the number of
    pictures changed (0: the stream already was one).

    All or nothing: the stream is gone through once without a change, and
    only when that reaches its end is it gone through again and changed, so
    a stream found broken halfway is left as it was (OncemoreError; §401)."""
    with open(path, "r+b") as f:
        if os.fstat(f.fileno()).st_size == 0:
            return 0
        with mmap.mmap(f.fileno(), 0) as m:
            try:
                _pass(m, write=False)
            except ValueError as e:
                raise OncemoreError(f"{path}: {e}; the file is left as it was",
                                    hint="Build again: the stream is written anew; if it "
                                         "is damaged again, the encoder is at fault.") from None
            n = _pass(m, write=True)
            m.flush()
            return n


def _pass(m, write):
    """Go through the video of the program stream `m` (a mmap), changing
    its flags when `write`; the number of pictures that are (or would be)
    changed. ValueError when it is not a program stream."""
    state = {"seq": None, "pictures": 0, "write": write}
    tail, where = b"", []
    for start, end in _video_payloads(m):
        data = tail + m[start:end]
        spans = (where, start, len(tail))
        if _flag(m, data, spans, state, len(data) - _WINDOW):
            return state["pictures"]
        keep = min(_WINDOW, len(data))
        tail = data[len(data) - keep:]
        where = [_at(spans, k) for k in range(len(data) - keep, len(data))]
    _flag(m, tail, (where, 0, len(tail)), state, len(tail))
    return state["pictures"]


def _at(spans, k):
    """The file offset of byte k of a window: the kept bytes, then the payload."""
    where, start, kept = spans
    return where[k] if k < kept else start + k - kept


def _flag(m, data, spans, state, limit):
    """Patch the start codes found at positions below `limit` of `data`
    (only count them, unless state["write"]).
    Returns True when the stream is no progressive sequence (nothing to do)."""
    i = 0
    while True:
        i = data.find(b"\x00\x00\x01\xb5", i)
        if i < 0 or i >= limit or i + 9 > len(data):
            return False
        ext = data[i + 4] >> 4
        if ext == 1:                                    # sequence extension
            if not data[i + 5] & 0x08:
                if state["seq"] is None:
                    return True
            else:
                state["seq"] = True
                p = _at(spans, i + 5)
                if state["write"]:
                    m[p] = m[p] & 0xF7                  # progressive_sequence = 0
        elif ext == 8 and state["seq"]:                 # picture coding extension
            p = _at(spans, i + 7)
            if not m[p] & 0x02:                         # (shown once: repeat_first_field 0)
                if state["write"]:
                    m[p] = m[p] | 0x80                  # top_field_first = 1
                state["pictures"] += 1
        i += 4


def _video_payloads(m):
    """(start, end) of each MPEG video PES packet's payload, in order."""
    size, o = len(m), 0
    while o + 4 <= size:
        if m[o:o + 3] != b"\x00\x00\x01":
            raise ValueError(f"not a program stream at byte {o}")
        code = m[o + 3]
        if code == 0xBA:                                # pack header (MPEG-2)
            if o + 14 > size:
                return
            o += 14 + (m[o + 13] & 7)
            continue
        if code == 0xB9:                                # end of the stream
            return
        if o + 6 > size:
            return
        length = int.from_bytes(m[o + 4:o + 6], "big")
        end = min(o + 6 + length, size)
        if 0xE0 <= code <= 0xEF and o + 9 <= end:
            yield o + 9 + m[o + 8], end
        o += 6 + length
