"""Write rust/src/codec_tables.rs: the tables of the text codecs and the
normalization step 4 of the Rust port reads (DECISIONS §402).

* cp932 (Shift_JIS as Japanese Windows writes it): every byte and pair of
  bytes Python's codec decodes, and what to;
* mac_roman (the names of old Mac fonts and of Photoshop's layers);
* NFKC (unicodedata.normalize, which namelist reads a heading with): each
  character's full compatibility decomposition, the canonical combining
  classes, and the pairs canonical composition joins.

    python rust/tools/codec_tables.py > rust/src/codec_tables.rs

The normalization tables come from the Python that runs this (its Unicode
version is written at the top); the parity cases use characters every
Python 3.11 to 3.13 knows alike.
"""

import sys
import unicodedata


def rows(items, per, fmt):
    out = []
    for i in range(0, len(items), per):
        out.append("    " + " ".join(fmt(x) for x in items[i:i + per]))
    return "\n".join(out)


def esc(s):
    return "".join(f"\\u{{{ord(c):x}}}" for c in s)


def main():
    out = ["//! Written by rust/tools/codec_tables.py; do not edit.",
           f"//! Unicode {unicodedata.unidata_version} (Python {sys.version.split()[0]}).", ""]
    # cp932
    single, double = [], []
    for b in range(256):
        try:
            single.append((b, ord(bytes([b]).decode("cp932"))))
        except UnicodeDecodeError:
            for t in range(256):
                try:
                    s = bytes([b, t]).decode("cp932")
                except UnicodeDecodeError:
                    continue
                assert len(s) == 1
                double.append((b << 8 | t, ord(s)))
    out.append(f"pub const CP932_SINGLE: &[(u8, u32)] = &[\n{rows(single, 6, lambda x: f'({x[0]}, 0x{x[1]:X}),')}\n];")
    out.append(f"pub const CP932_DOUBLE: &[(u16, u32)] = &[\n{rows(double, 6, lambda x: f'(0x{x[0]:X}, 0x{x[1]:X}),')}\n];")
    mac = [ord(bytes([b]).decode("mac_roman")) for b in range(128, 256)]
    out.append(f"pub const MAC_ROMAN: [u32; 128] = [\n{rows(mac, 8, lambda x: f'0x{x:X},')}\n];")
    # NFKC
    decomp, ccc, comp = [], [], []
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF or 0xAC00 <= cp <= 0xD7A3:
            continue
        c = chr(cp)
        d = unicodedata.normalize("NFKD", c)
        if d != c:
            decomp.append((cp, d))
        k = unicodedata.combining(c)
        if k:
            ccc.append((cp, k))
        field = unicodedata.decomposition(c)
        if field and not field.startswith("<"):
            parts = [int(x, 16) for x in field.split()]
            if len(parts) == 2 and unicodedata.normalize("NFC", chr(parts[0]) + chr(parts[1])) == c:
                comp.append((parts[0], parts[1], cp))
    comp.sort()
    nfkd = rows(decomp, 4, lambda x: f'(0x{x[0]:X}, "{esc(x[1])}"),')
    out.append(f"pub const NFKD: &[(u32, &str)] = &[\n{nfkd}\n];")
    out.append(f"pub const CCC: &[(u32, u8)] = &[\n{rows(ccc, 8, lambda x: f'(0x{x[0]:X}, {x[1]}),')}\n];")
    out.append(f"pub const COMPOSE: &[(u32, u32, u32)] = &[\n{rows(comp, 4, lambda x: f'(0x{x[0]:X}, 0x{x[1]:X}, 0x{x[2]:X}),')}\n];")
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
