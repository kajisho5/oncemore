//! What oncemore asks of Python's zlib module, byte for byte: crc32,
//! compress (the bytes zlib 1.2.12 to 1.3.1 make, as png4 and psd write a
//! PNG and zipfile writes a workbook's parts), decompress, and a
//! decompressobj's decompress(data, max_length) with zlib's errors in
//! Python's words.
//!
//! Written from the DEFLATE and zlib formats (RFC 1950, RFC 1951) and
//! zlib's published algorithm: the lazy-matching compressor with its
//! levels' parameters (a hash of three bytes chained over a 32 KiB window,
//! a match taken only when the next is not longer), blocks ended every
//! 16383 symbols and coded stored, with the fixed codes or with codes of
//! their own, whichever is shortest, and the Huffman trees built as zlib
//! builds them (the heap ordered by frequency then depth, lengths over 15
//! moved down). The parity tests compare every byte with Python's.

/// zlib.crc32(data) & 0xFFFFFFFF
pub fn crc32(data: &[u8]) -> u32 {
    crc32_update(0, data)
}

pub fn crc32_update(crc: u32, data: &[u8]) -> u32 {
    static TABLE: std::sync::OnceLock<[u32; 256]> = std::sync::OnceLock::new();
    let t = TABLE.get_or_init(|| {
        let mut t = [0u32; 256];
        for (n, e) in t.iter_mut().enumerate() {
            let mut c = n as u32;
            for _ in 0..8 {
                c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
            }
            *e = c;
        }
        t
    });
    let mut c = !crc;
    for &b in data {
        c = t[((c ^ b as u32) & 0xff) as usize] ^ (c >> 8);
    }
    !c
}

pub fn adler32(data: &[u8]) -> u32 {
    let (mut a, mut b) = (1u32, 0u32);
    for chunk in data.chunks(5552) {
        for &x in chunk {
            a += x as u32;
            b += a;
        }
        a %= 65521;
        b %= 65521;
    }
    b << 16 | a
}

// -- deflate ------------------------------------------------------------------------

const WSIZE: usize = 1 << 15;
const WMASK: usize = WSIZE - 1;
const HASH_BITS: usize = 15;
const HASH_SIZE: usize = 1 << HASH_BITS;
const HASH_MASK: usize = HASH_SIZE - 1;
const HASH_SHIFT: usize = (HASH_BITS + 3 - 1) / 3;
const MIN_MATCH: usize = 3;
const MAX_MATCH: usize = 258;
const MIN_LOOKAHEAD: usize = MAX_MATCH + MIN_MATCH + 1;
const MAX_DIST: usize = WSIZE - MIN_LOOKAHEAD;
const TOO_FAR: usize = 4096;
const LIT_BUFSIZE: usize = 1 << (8 + 6);
const SYM_END: usize = LIT_BUFSIZE - 1;
const NIL: usize = 0;

const LENGTH_CODES: usize = 29;
const LITERALS: usize = 256;
const L_CODES: usize = LITERALS + 1 + LENGTH_CODES;
const D_CODES: usize = 30;
const BL_CODES: usize = 19;
const HEAP_SIZE: usize = 2 * L_CODES + 1;
const MAX_BITS: usize = 15;
const MAX_BL_BITS: usize = 7;
const END_BLOCK: usize = 256;
const REP_3_6: usize = 16;
const REPZ_3_10: usize = 17;
const REPZ_11_138: usize = 18;

const EXTRA_LBITS: [u8; LENGTH_CODES] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
const EXTRA_DBITS: [u8; D_CODES] =
    [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
const EXTRA_BLBITS: [u8; BL_CODES] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 3, 7];
const BL_ORDER: [usize; BL_CODES] = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

struct Statics {
    ltree: Vec<Ct>,
    dtree: Vec<Ct>,
    length_code: [u8; 256],
    dist_code: [u8; 512],
    base_length: [u16; LENGTH_CODES],
    base_dist: [u16; D_CODES],
}

fn statics() -> &'static Statics {
    static S: std::sync::OnceLock<Statics> = std::sync::OnceLock::new();
    S.get_or_init(|| {
        let mut length_code = [0u8; 256];
        let mut base_length = [0u16; LENGTH_CODES];
        let mut length = 0usize;
        for code in 0..LENGTH_CODES - 1 {
            base_length[code] = length as u16;
            for _ in 0..(1 << EXTRA_LBITS[code]) {
                length_code[length] = code as u8;
                length += 1;
            }
        }
        length_code[length - 1] = (LENGTH_CODES - 1) as u8;
        let mut dist_code = [0u8; 512];
        let mut base_dist = [0u16; D_CODES];
        let mut dist = 0usize;
        for code in 0..16 {
            base_dist[code] = dist as u16;
            for _ in 0..(1 << EXTRA_DBITS[code]) {
                dist_code[dist] = code as u8;
                dist += 1;
            }
        }
        dist >>= 7;
        for code in 16..D_CODES {
            base_dist[code] = (dist << 7) as u16;
            for _ in 0..(1 << (EXTRA_DBITS[code] - 7)) {
                dist_code[256 + dist] = code as u8;
                dist += 1;
            }
        }
        let mut ltree = vec![Ct::default(); L_CODES + 2];
        let mut bl_count = [0u16; MAX_BITS + 1];
        for (n, t) in ltree.iter_mut().enumerate() {
            t.len = match n {
                0..=143 => 8,
                144..=255 => 9,
                256..=279 => 7,
                _ => 8,
            };
            bl_count[t.len as usize] += 1;
        }
        gen_codes(&mut ltree, L_CODES + 1, &bl_count);
        let mut dtree = vec![Ct::default(); D_CODES];
        for (n, t) in dtree.iter_mut().enumerate() {
            t.len = 5;
            t.code = bi_reverse(n as u32, 5) as u16;
        }
        Statics { ltree, dtree, length_code, dist_code, base_length, base_dist }
    })
}

#[derive(Clone, Copy, Default)]
struct Ct {
    freq: u16,
    code: u16,
    dad: u16,
    len: u16,
}

fn bi_reverse(mut code: u32, len: usize) -> u32 {
    let mut res = 0;
    for _ in 0..len {
        res = (res << 1) | (code & 1);
        code >>= 1;
    }
    res
}

fn gen_codes(tree: &mut [Ct], max_code: usize, bl_count: &[u16]) {
    let mut next_code = [0u32; MAX_BITS + 1];
    let mut code = 0u32;
    for bits in 1..=MAX_BITS {
        code = (code + bl_count[bits - 1] as u32) << 1;
        next_code[bits] = code;
    }
    for t in tree.iter_mut().take(max_code + 1) {
        let len = t.len as usize;
        if len == 0 {
            continue;
        }
        t.code = bi_reverse(next_code[len], len) as u16;
        next_code[len] += 1;
    }
}

#[derive(Clone, Copy)]
enum Which {
    L,
    D,
    Bl,
}

struct Bits {
    out: Vec<u8>,
    buf: u64,
    n: u32,
}

impl Bits {
    fn send(&mut self, value: u32, len: u32) {
        self.buf |= (value as u64) << self.n;
        self.n += len;
        while self.n >= 8 {
            self.out.push(self.buf as u8);
            self.buf >>= 8;
            self.n -= 8;
        }
    }
    fn windup(&mut self) {
        if self.n > 0 {
            self.out.push(self.buf as u8);
        }
        self.buf = 0;
        self.n = 0;
    }
}

struct Deflate<'a> {
    input: &'a [u8],
    next_in: usize,
    window: Vec<u8>,
    prev: Vec<usize>,
    head: Vec<usize>,
    ins_h: usize,
    strstart: usize,
    block_start: i64,
    lookahead: usize,
    insert: usize,
    match_length: usize,
    prev_length: usize,
    match_available: bool,
    match_start: usize,
    prev_match: usize,
    good_match: usize,
    max_lazy: usize,
    nice_match: usize,
    max_chain: usize,
    ltree: Vec<Ct>,
    dtree: Vec<Ct>,
    bltree: Vec<Ct>,
    lmax: usize,
    dmax: usize,
    heap: Vec<usize>,
    heap_len: usize,
    heap_max: usize,
    depth: Vec<u8>,
    bl_count: [u16; MAX_BITS + 1],
    syms: Vec<(usize, usize)>,
    opt_len: u64,
    static_len: u64,
    bits: Bits,
}

impl Deflate<'_> {
    fn update_hash(&mut self, c: u8) {
        self.ins_h = ((self.ins_h << HASH_SHIFT) ^ c as usize) & HASH_MASK;
    }

    fn insert_string(&mut self, s: usize) -> usize {
        self.update_hash(self.window[s + MIN_MATCH - 1]);
        let h = self.head[self.ins_h];
        self.prev[s & WMASK] = h;
        self.head[self.ins_h] = s;
        h
    }

    fn slide_hash(&mut self) {
        for m in self.head.iter_mut().chain(self.prev.iter_mut()) {
            *m = if *m >= WSIZE { *m - WSIZE } else { NIL };
        }
    }

    fn fill_window(&mut self) {
        loop {
            let mut more = 2 * WSIZE - self.lookahead - self.strstart;
            if self.strstart >= WSIZE + MAX_DIST {
                self.window.copy_within(WSIZE..2 * WSIZE - more, 0);
                self.match_start = self.match_start.wrapping_sub(WSIZE);
                self.strstart -= WSIZE;
                self.block_start -= WSIZE as i64;
                if self.insert > self.strstart {
                    self.insert = self.strstart;
                }
                self.slide_hash();
                more += WSIZE;
            }
            let avail = self.input.len() - self.next_in;
            if avail == 0 {
                break;
            }
            let n = avail.min(more);
            let at = self.strstart + self.lookahead;
            self.window[at..at + n].copy_from_slice(&self.input[self.next_in..self.next_in + n]);
            self.next_in += n;
            self.lookahead += n;
            if self.lookahead + self.insert >= MIN_MATCH {
                let mut s = self.strstart - self.insert;
                self.ins_h = self.window[s] as usize;
                self.update_hash(self.window[s + 1]);
                while self.insert > 0 {
                    self.update_hash(self.window[s + MIN_MATCH - 1]);
                    self.prev[s & WMASK] = self.head[self.ins_h];
                    self.head[self.ins_h] = s;
                    s += 1;
                    self.insert -= 1;
                    if self.lookahead + self.insert < MIN_MATCH {
                        break;
                    }
                }
            }
            if !(self.lookahead < MIN_LOOKAHEAD && self.next_in < self.input.len()) {
                break;
            }
        }
        // (the bytes past the data are zeros, as zlib's high-water mark
        // makes them; they never decide a match)
        let end = (self.strstart + self.lookahead + MAX_MATCH).min(2 * WSIZE);
        for b in &mut self.window[self.strstart + self.lookahead..end] {
            *b = 0;
        }
    }

    fn longest_match(&mut self, mut cur: usize) -> usize {
        let mut chain = self.max_chain;
        let scan = self.strstart;
        let mut best_len = self.prev_length;
        let mut nice = self.nice_match;
        let limit = if self.strstart > MAX_DIST { self.strstart - MAX_DIST } else { NIL };
        let w = &self.window;
        let mut scan_end1 = w[scan + best_len - 1];
        let mut scan_end = w[scan + best_len];
        if self.prev_length >= self.good_match {
            chain >>= 2;
        }
        if nice > self.lookahead {
            nice = self.lookahead;
        }
        loop {
            let m = cur;
            let skip = w[m + best_len] != scan_end
                || w[m + best_len - 1] != scan_end1
                || w[m] != w[scan]
                || w[m + 1] != w[scan + 1];
            if !skip {
                // (byte 2 is not compared: the hash says it is the same)
                let mut len = 2;
                while len < MAX_MATCH && w[scan + len + 1] == w[m + len + 1] {
                    len += 1;
                }
                let len = if len < MAX_MATCH { len + 1 } else { len };
                if len > best_len {
                    self.match_start = cur;
                    best_len = len;
                    if len >= nice {
                        break;
                    }
                    scan_end1 = w[scan + best_len - 1];
                    scan_end = w[scan + best_len];
                }
            }
            cur = self.prev[cur & WMASK];
            if cur <= limit {
                break;
            }
            chain -= 1;
            if chain == 0 {
                break;
            }
        }
        best_len.min(self.lookahead)
    }

    fn tally(&mut self, dist: usize, lc: usize) -> bool {
        let s = statics();
        self.syms.push((dist, lc));
        if dist == 0 {
            self.ltree[lc].freq += 1;
        } else {
            let d = dist - 1;
            self.ltree[s.length_code[lc] as usize + LITERALS + 1].freq += 1;
            self.dtree[d_code(d)].freq += 1;
        }
        self.syms.len() == SYM_END
    }

    fn init_block(&mut self) {
        for t in self.ltree.iter_mut().take(L_CODES) {
            t.freq = 0;
        }
        for t in self.dtree.iter_mut().take(D_CODES) {
            t.freq = 0;
        }
        for t in self.bltree.iter_mut().take(BL_CODES) {
            t.freq = 0;
        }
        self.ltree[END_BLOCK].freq = 1;
        self.opt_len = 0;
        self.static_len = 0;
        self.syms.clear();
    }

    fn tree(&mut self, w: Which) -> &mut Vec<Ct> {
        match w {
            Which::L => &mut self.ltree,
            Which::D => &mut self.dtree,
            Which::Bl => &mut self.bltree,
        }
    }

    fn smaller(tree: &[Ct], depth: &[u8], n: usize, m: usize) -> bool {
        tree[n].freq < tree[m].freq || (tree[n].freq == tree[m].freq && depth[n] <= depth[m])
    }

    fn pqdownheap(&mut self, w: Which, mut k: usize) {
        let tree = std::mem::take(self.tree(w));
        let v = self.heap[k];
        let mut j = k << 1;
        while j <= self.heap_len {
            if j < self.heap_len && Self::smaller(&tree, &self.depth, self.heap[j + 1], self.heap[j]) {
                j += 1;
            }
            if Self::smaller(&tree, &self.depth, v, self.heap[j]) {
                break;
            }
            self.heap[k] = self.heap[j];
            k = j;
            j <<= 1;
        }
        self.heap[k] = v;
        *self.tree(w) = tree;
    }

    fn build_tree(&mut self, w: Which) {
        let s = statics();
        let (elems, stree, extra, base, max_length): (usize, Option<&Vec<Ct>>, &[u8], usize, usize) = match w {
            Which::L => (L_CODES, Some(&s.ltree), &EXTRA_LBITS, LITERALS + 1, MAX_BITS),
            Which::D => (D_CODES, Some(&s.dtree), &EXTRA_DBITS, 0, MAX_BITS),
            Which::Bl => (BL_CODES, None, &EXTRA_BLBITS, 0, MAX_BL_BITS),
        };
        let mut max_code: i64 = -1;
        self.heap_len = 0;
        self.heap_max = HEAP_SIZE;
        for n in 0..elems {
            if self.tree(w)[n].freq != 0 {
                self.heap_len += 1;
                self.heap[self.heap_len] = n;
                max_code = n as i64;
                self.depth[n] = 0;
            } else {
                self.tree(w)[n].len = 0;
            }
        }
        while self.heap_len < 2 {
            let node = if max_code < 2 {
                max_code += 1;
                max_code as usize
            } else {
                0
            };
            self.heap_len += 1;
            self.heap[self.heap_len] = node;
            self.tree(w)[node].freq = 1;
            self.depth[node] = 0;
            self.opt_len = self.opt_len.wrapping_sub(1);
            if let Some(st) = stree {
                self.static_len = self.static_len.wrapping_sub(st[node].len as u64);
            }
        }
        let max_code = max_code as usize;
        for n in (1..=self.heap_len / 2).rev() {
            self.pqdownheap(w, n);
        }
        let mut node = elems;
        loop {
            // pqremove
            let n = self.heap[1];
            self.heap[1] = self.heap[self.heap_len];
            self.heap_len -= 1;
            self.pqdownheap(w, 1);
            let m = self.heap[1];
            self.heap_max -= 1;
            self.heap[self.heap_max] = n;
            self.heap_max -= 1;
            self.heap[self.heap_max] = m;
            let t = self.tree(w);
            t[node].freq = t[n].freq.wrapping_add(t[m].freq);
            t[n].dad = node as u16;
            t[m].dad = node as u16;
            self.depth[node] = self.depth[n].max(self.depth[m]) + 1;
            self.heap[1] = node;
            node += 1;
            self.pqdownheap(w, 1);
            if self.heap_len < 2 {
                break;
            }
        }
        self.heap_max -= 1;
        self.heap[self.heap_max] = self.heap[1];
        self.gen_bitlen(w, max_code, stree, extra, base, max_length);
        let bl_count = self.bl_count;
        gen_codes(self.tree(w), max_code, &bl_count);
        match w {
            Which::L => self.lmax = max_code,
            Which::D => self.dmax = max_code,
            Which::Bl => {}
        }
    }

    fn gen_bitlen(&mut self, w: Which, max_code: usize, stree: Option<&Vec<Ct>>, extra: &[u8], base: usize,
                  max_length: usize) {
        self.bl_count = [0; MAX_BITS + 1];
        let root = self.heap[self.heap_max];
        self.tree(w)[root].len = 0;
        let mut overflow = 0i64;
        let mut h = self.heap_max + 1;
        while h < HEAP_SIZE {
            let n = self.heap[h];
            let t = self.tree(w);
            let mut bits = t[t[n].dad as usize].len as usize + 1;
            if bits > max_length {
                bits = max_length;
                overflow += 1;
            }
            t[n].len = bits as u16;
            h += 1;
            if n > max_code {
                continue;
            }
            self.bl_count[bits] += 1;
            let xbits = if n >= base { extra[n - base] as u64 } else { 0 };
            let f = self.tree(w)[n].freq as u64;
            self.opt_len = self.opt_len.wrapping_add(f * (bits as u64 + xbits));
            if let Some(st) = stree {
                self.static_len = self.static_len.wrapping_add(f * (st[n].len as u64 + xbits));
            }
        }
        if overflow == 0 {
            return;
        }
        loop {
            let mut bits = max_length - 1;
            while self.bl_count[bits] == 0 {
                bits -= 1;
            }
            self.bl_count[bits] -= 1;
            self.bl_count[bits + 1] += 2;
            self.bl_count[max_length] -= 1;
            overflow -= 2;
            if overflow <= 0 {
                break;
            }
        }
        let mut h = HEAP_SIZE;
        for bits in (1..=max_length).rev() {
            let mut n = self.bl_count[bits];
            while n != 0 {
                h -= 1;
                let m = self.heap[h];
                if m > max_code {
                    continue;
                }
                let (tl, tf) = (self.tree(w)[m].len as u64, self.tree(w)[m].freq as u64);
                if tl as usize != bits {
                    self.opt_len = self.opt_len.wrapping_add((bits as u64).wrapping_sub(tl).wrapping_mul(tf));
                    self.tree(w)[m].len = bits as u16;
                }
                n -= 1;
            }
        }
    }

    fn scan_tree(&mut self, w: Which, max_code: usize) {
        let mut prevlen: i64 = -1;
        let mut nextlen = self.tree(w)[0].len as usize;
        let mut count = 0;
        let (mut max_count, mut min_count) = if nextlen == 0 { (138, 3) } else { (7, 4) };
        self.tree(w)[max_code + 1].len = 0xffff;
        for n in 0..=max_code {
            let curlen = nextlen;
            nextlen = self.tree(w)[n + 1].len as usize;
            count += 1;
            if count < max_count && curlen == nextlen {
                continue;
            } else if count < min_count {
                self.bltree[curlen].freq += count as u16;
            } else if curlen != 0 {
                if curlen as i64 != prevlen {
                    self.bltree[curlen].freq += 1;
                }
                self.bltree[REP_3_6].freq += 1;
            } else if count <= 10 {
                self.bltree[REPZ_3_10].freq += 1;
            } else {
                self.bltree[REPZ_11_138].freq += 1;
            }
            count = 0;
            prevlen = curlen as i64;
            (max_count, min_count) = if nextlen == 0 {
                (138, 3)
            } else if curlen == nextlen {
                (6, 3)
            } else {
                (7, 4)
            };
        }
    }

    fn send_code(&mut self, c: usize, tree: Which) {
        let t = self.tree(tree)[c];
        self.bits.send(t.code as u32, t.len as u32);
    }

    fn send_tree(&mut self, w: Which, max_code: usize) {
        let mut prevlen: i64 = -1;
        let mut nextlen = self.tree(w)[0].len as usize;
        let mut count = 0;
        let (mut max_count, mut min_count) = if nextlen == 0 { (138, 3) } else { (7, 4) };
        for n in 0..=max_code {
            let curlen = nextlen;
            nextlen = self.tree(w)[n + 1].len as usize;
            count += 1;
            if count < max_count && curlen == nextlen {
                continue;
            } else if count < min_count {
                while count > 0 {
                    self.send_code(curlen, Which::Bl);
                    count -= 1;
                }
            } else if curlen != 0 {
                if curlen as i64 != prevlen {
                    self.send_code(curlen, Which::Bl);
                    count -= 1;
                }
                self.send_code(REP_3_6, Which::Bl);
                self.bits.send(count as u32 - 3, 2);
            } else if count <= 10 {
                self.send_code(REPZ_3_10, Which::Bl);
                self.bits.send(count as u32 - 3, 3);
            } else {
                self.send_code(REPZ_11_138, Which::Bl);
                self.bits.send(count as u32 - 11, 7);
            }
            count = 0;
            prevlen = curlen as i64;
            (max_count, min_count) = if nextlen == 0 {
                (138, 3)
            } else if curlen == nextlen {
                (6, 3)
            } else {
                (7, 4)
            };
        }
    }

    fn build_bl_tree(&mut self) -> usize {
        let (l, d) = (self.lmax, self.dmax);
        self.scan_tree(Which::L, l);
        self.scan_tree(Which::D, d);
        self.build_tree(Which::Bl);
        let mut max_blindex = BL_CODES - 1;
        while max_blindex >= 3 {
            if self.bltree[BL_ORDER[max_blindex]].len != 0 {
                break;
            }
            max_blindex -= 1;
        }
        self.opt_len = self.opt_len.wrapping_add(3 * (max_blindex as u64 + 1) + 5 + 5 + 4);
        max_blindex
    }

    fn compress_block(&mut self, fixed: bool) {
        let s = statics();
        let syms = std::mem::take(&mut self.syms);
        let code = |this: &mut Self, c: usize, dist: bool| {
            let t = match (fixed, dist) {
                (true, false) => s.ltree[c],
                (true, true) => s.dtree[c],
                (false, false) => this.ltree[c],
                (false, true) => this.dtree[c],
            };
            this.bits.send(t.code as u32, t.len as u32);
        };
        for &(dist, lc) in &syms {
            if dist == 0 {
                code(self, lc, false);
            } else {
                let c = s.length_code[lc] as usize;
                code(self, c + LITERALS + 1, false);
                let extra = EXTRA_LBITS[c] as u32;
                if extra != 0 {
                    self.bits.send((lc - s.base_length[c] as usize) as u32, extra);
                }
                let d = dist - 1;
                let c = d_code(d);
                code(self, c, true);
                let extra = EXTRA_DBITS[c] as u32;
                if extra != 0 {
                    self.bits.send((d - s.base_dist[c] as usize) as u32, extra);
                }
            }
        }
        code(self, END_BLOCK, false);
        self.syms = syms;
    }

    fn flush_block(&mut self, last: bool) {
        let stored_len = (self.strstart as i64 - self.block_start) as u64;
        self.build_tree(Which::L);
        self.build_tree(Which::D);
        let max_blindex = self.build_bl_tree();
        let mut opt_lenb = self.opt_len.wrapping_add(3 + 7) >> 3;
        let static_lenb = self.static_len.wrapping_add(3 + 7) >> 3;
        if static_lenb <= opt_lenb {
            opt_lenb = static_lenb;
        }
        if stored_len + 4 <= opt_lenb && self.block_start >= 0 {
            self.bits.send(last as u32, 3);
            self.bits.windup();
            let n = stored_len as u16;
            self.bits.out.extend_from_slice(&n.to_le_bytes());
            self.bits.out.extend_from_slice(&(!n).to_le_bytes());
            let at = self.block_start as usize;
            let bytes = self.window[at..at + stored_len as usize].to_vec();
            self.bits.out.extend_from_slice(&bytes);
        } else if static_lenb == opt_lenb {
            self.bits.send(2 + last as u32, 3);
            self.compress_block(true);
        } else {
            self.bits.send(4 + last as u32, 3);
            let (lcodes, dcodes, blcodes) = (self.lmax + 1, self.dmax + 1, max_blindex + 1);
            self.bits.send(lcodes as u32 - 257, 5);
            self.bits.send(dcodes as u32 - 1, 5);
            self.bits.send(blcodes as u32 - 4, 4);
            for &o in BL_ORDER.iter().take(blcodes) {
                let len = self.bltree[o].len;
                self.bits.send(len as u32, 3);
            }
            self.send_tree(Which::L, lcodes - 1);
            self.send_tree(Which::D, dcodes - 1);
            self.compress_block(false);
        }
        self.init_block();
        if last {
            self.bits.windup();
        }
        self.block_start = self.strstart as i64;
    }

    fn run(&mut self) {
        loop {
            if self.lookahead < MIN_LOOKAHEAD {
                self.fill_window();
                if self.lookahead == 0 {
                    break;
                }
            }
            let mut hash_head = NIL;
            if self.lookahead >= MIN_MATCH {
                hash_head = self.insert_string(self.strstart);
            }
            self.prev_length = self.match_length;
            self.prev_match = self.match_start;
            self.match_length = MIN_MATCH - 1;
            if hash_head != NIL && self.prev_length < self.max_lazy && self.strstart - hash_head <= MAX_DIST {
                self.match_length = self.longest_match(hash_head);
                if self.match_length <= 5
                    && self.match_length == MIN_MATCH
                    && self.strstart - self.match_start > TOO_FAR
                {
                    self.match_length = MIN_MATCH - 1;
                }
            }
            if self.prev_length >= MIN_MATCH && self.match_length <= self.prev_length {
                let max_insert = self.strstart + self.lookahead - MIN_MATCH;
                let flush = self.tally(self.strstart - 1 - self.prev_match, self.prev_length - MIN_MATCH);
                self.lookahead -= self.prev_length - 1;
                self.prev_length -= 2;
                loop {
                    self.strstart += 1;
                    if self.strstart <= max_insert {
                        self.insert_string(self.strstart);
                    }
                    self.prev_length -= 1;
                    if self.prev_length == 0 {
                        break;
                    }
                }
                self.match_available = false;
                self.match_length = MIN_MATCH - 1;
                self.strstart += 1;
                if flush {
                    self.flush_block(false);
                }
            } else if self.match_available {
                let flush = self.tally(0, self.window[self.strstart - 1] as usize);
                if flush {
                    self.flush_block(false);
                }
                self.strstart += 1;
                self.lookahead -= 1;
            } else {
                self.match_available = true;
                self.strstart += 1;
                self.lookahead -= 1;
            }
        }
        if self.match_available {
            self.tally(0, self.window[self.strstart - 1] as usize);
            self.match_available = false;
        }
        self.flush_block(true);
    }
}

fn d_code(dist: usize) -> usize {
    let s = statics();
    if dist < 256 {
        s.dist_code[dist] as usize
    } else {
        s.dist_code[256 + (dist >> 7)] as usize
    }
}

/// The raw DEFLATE bytes zlib makes of `data` at `level` (4 to 9: the
/// lazy-matching levels; Z_DEFAULT_COMPRESSION is 6).
pub fn deflate_raw(data: &[u8], level: i32) -> Vec<u8> {
    let (good, lazy, nice, chain) = match level {
        4 => (4, 4, 16, 16),
        5 => (8, 16, 32, 32),
        6 => (8, 16, 128, 128),
        7 => (8, 32, 128, 256),
        8 => (32, 128, 258, 1024),
        _ => (32, 258, 258, 4096),
    };
    let mut d = Deflate {
        input: data,
        next_in: 0,
        window: vec![0; 2 * WSIZE],
        prev: vec![NIL; WSIZE],
        head: vec![NIL; HASH_SIZE],
        ins_h: 0,
        strstart: 0,
        block_start: 0,
        lookahead: 0,
        insert: 0,
        match_length: MIN_MATCH - 1,
        prev_length: MIN_MATCH - 1,
        match_available: false,
        match_start: 0,
        prev_match: 0,
        good_match: good,
        max_lazy: lazy,
        nice_match: nice,
        max_chain: chain,
        ltree: vec![Ct::default(); HEAP_SIZE],
        dtree: vec![Ct::default(); 2 * D_CODES + 1],
        bltree: vec![Ct::default(); 2 * BL_CODES + 1],
        lmax: 0,
        dmax: 0,
        heap: vec![0; 2 * L_CODES + 1],
        heap_len: 0,
        heap_max: 0,
        depth: vec![0; 2 * L_CODES + 1],
        bl_count: [0; MAX_BITS + 1],
        syms: Vec::with_capacity(SYM_END),
        opt_len: 0,
        static_len: 0,
        bits: Bits { out: Vec::with_capacity(data.len() / 2 + 64), buf: 0, n: 0 },
    };
    d.init_block();
    d.run();
    d.bits.out
}

/// zlib.compress(data, level)
pub fn compress(data: &[u8], level: i32) -> Vec<u8> {
    let level = if level < 0 { 6 } else { level };
    let flags: u16 = if level < 2 {
        0
    } else if level < 6 {
        1
    } else if level == 6 {
        2
    } else {
        3
    };
    let mut header: u16 = (8 + ((15 - 8) << 4)) << 8 | flags << 6;
    header += 31 - header % 31;
    let mut out = header.to_be_bytes().to_vec();
    out.extend(deflate_raw(data, level));
    out.extend_from_slice(&adler32(data).to_be_bytes());
    out
}

// -- inflate ------------------------------------------------------------------------

/// How an inflate stopped.
#[derive(Debug, PartialEq)]
pub enum Inflated {
    /// the end of the stream (and how many bytes of the input it used)
    End(usize),
    /// all the input read, the stream not ended
    More,
    /// the output full (max_length)
    Full,
}

/// A zlib error as Python words it after "Error -3 while ..." (the code
/// and zlib's message).
pub type ZErr = (i32, Option<&'static str>);

struct In<'a> {
    data: &'a [u8],
    pos: usize,
    hold: u64,
    bits: u32,
}

/// Out of input: inflate waits for more.
struct Short;

impl In<'_> {
    fn need(&mut self, n: u32) -> std::result::Result<(), Short> {
        while self.bits < n {
            if self.pos >= self.data.len() {
                return Err(Short);
            }
            self.hold |= (self.data[self.pos] as u64) << self.bits;
            self.pos += 1;
            self.bits += 8;
        }
        Ok(())
    }
    fn peek(&self, n: u32) -> u32 {
        (self.hold & ((1u64 << n) - 1)) as u32
    }
    fn drop_(&mut self, n: u32) {
        self.hold >>= n;
        self.bits -= n;
    }
    fn take(&mut self, n: u32) -> std::result::Result<u32, Short> {
        self.need(n)?;
        let v = self.peek(n);
        self.drop_(n);
        Ok(v)
    }
    fn byte_align(&mut self) {
        let r = self.bits & 7;
        self.drop_(r);
    }
}

/// A Huffman code as zlib's tables decode it: the canonical code of the
/// lengths, with zlib's cases for no code at all (every pattern a 1-bit
/// invalid code) and one code of one bit (the other bit invalid).
struct Huff {
    count: [u16; 16],
    symbol: Vec<u16>,
    empty: bool,
}

enum Code {
    Sym(u16),
    Invalid,
}

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Codes,
    Lens,
    Dists,
}

impl Huff {
    /// inflate_table's checks: Err for an over-subscribed or incomplete set
    fn new(lens: &[u16], kind: Kind) -> std::result::Result<Huff, ()> {
        let mut count = [0u16; 16];
        for &l in lens {
            count[l as usize] += 1;
        }
        let max = (1..16).rev().find(|&m| count[m] != 0).unwrap_or(0);
        if max == 0 {
            return Ok(Huff { count, symbol: vec![], empty: true });
        }
        let mut left: i32 = 1;
        for &c in count.iter().skip(1) {
            left <<= 1;
            left -= c as i32;
            if left < 0 {
                return Err(());
            }
        }
        if left > 0 && (kind == Kind::Codes || max != 1) {
            return Err(());
        }
        let mut offs = [0u16; 16];
        for len in 1..15 {
            offs[len + 1] = offs[len] + count[len];
        }
        let mut symbol = vec![0u16; lens.len()];
        for (s, &l) in lens.iter().enumerate() {
            if l != 0 {
                symbol[offs[l as usize] as usize] = s as u16;
                offs[l as usize] += 1;
            }
        }
        count[0] = 0;
        Ok(Huff { count, symbol, empty: false })
    }

    fn decode(&self, r: &mut In) -> std::result::Result<Code, Short> {
        if self.empty {
            r.take(1)?;
            return Ok(Code::Invalid);
        }
        // (one code of one bit: the other bit is an invalid code)
        let single = self.count[1] == 1 && self.count.iter().skip(2).all(|&c| c == 0);
        let (mut code, mut first, mut index) = (0i32, 0i32, 0i32);
        let mut used = 0u32;
        for len in 1..16 {
            r.need(used + 1)?;
            code |= ((r.hold >> used) & 1) as i32;
            used += 1;
            let count = self.count[len] as i32;
            if code - count < first {
                r.drop_(used);
                return Ok(Code::Sym(self.symbol[(index + (code - first)) as usize]));
            }
            if single {
                r.drop_(used);
                return Ok(Code::Invalid);
            }
            index += count;
            first += count;
            first <<= 1;
            code <<= 1;
        }
        r.drop_(used);
        Ok(Code::Invalid)
    }
}

const LBASE: [u16; 29] =
    [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
const LEXT: [u8; 29] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
const DBASE: [u16; 30] = [
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097,
    6145, 8193, 12289, 16385, 24577,
];
const DEXT: [u8; 30] = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];

fn fixed() -> &'static (Huff, Huff) {
    static F: std::sync::OnceLock<(Huff, Huff)> = std::sync::OnceLock::new();
    F.get_or_init(|| {
        let mut l = vec![0u16; 288];
        for (n, x) in l.iter_mut().enumerate() {
            *x = match n {
                0..=143 => 8,
                144..=255 => 9,
                256..=279 => 7,
                _ => 8,
            };
        }
        let d = vec![5u16; 32];
        (Huff::new(&l, Kind::Lens).ok().unwrap(), Huff::new(&d, Kind::Dists).ok().unwrap())
    })
}

/// zlib's inflate on `data` (a zlib stream, or raw DEFLATE when `raw`),
/// writing at most `max` bytes: the output, and how it stopped or the
/// error. After the output is full it goes on as zlib does until the next
/// byte it would write (a block's end, the next block's header and codes,
/// the check value are read, and their errors raised).
pub fn inflate(data: &[u8], raw: bool, max: Option<usize>) -> (Vec<u8>, Result<Inflated, ZErr>) {
    let mut out = Vec::new();
    let r = run_inflate(data, raw, max, &mut out);
    (out, r)
}

fn bad(msg: &'static str) -> Result<Inflated, ZErr> {
    Err((-3, Some(msg)))
}

fn run_inflate(data: &[u8], raw: bool, max: Option<usize>, out: &mut Vec<u8>) -> Result<Inflated, ZErr> {
    let mut r = In { data, pos: 0, hold: 0, bits: 0 };
    let left = |out: &Vec<u8>| max.is_none_or(|m| out.len() < m);
    macro_rules! get {
        ($e:expr) => {
            match $e {
                Ok(v) => v,
                Err(Short) => return Ok(Inflated::More),
            }
        };
    }
    if !raw {
        get!(r.need(16));
        let cmf = r.peek(8);
        let flg = (r.hold >> 8 & 0xff) as u32;
        if (cmf << 8 | flg) % 31 != 0 {
            return bad("incorrect header check");
        }
        if cmf & 15 != 8 {
            return bad("unknown compression method");
        }
        if (cmf >> 4) + 8 > 15 {
            return bad("invalid window size");
        }
        r.drop_(16);
        if flg & 0x20 != 0 {
            get!(r.need(32));
            return Err((2, None));
        }
    }
    loop {
        let last = get!(r.take(1));
        let kind = get!(r.take(2));
        match kind {
            0 => {
                r.byte_align();
                let v = get!(r.take(32));
                if v & 0xffff != (v >> 16) ^ 0xffff {
                    return bad("invalid stored block lengths");
                }
                let mut n = (v & 0xffff) as usize;
                while n > 0 {
                    if !left(out) {
                        return Ok(Inflated::Full);
                    }
                    let b = get!(r.take(8));
                    out.push(b as u8);
                    n -= 1;
                }
            }
            1 => {
                let (l, d) = fixed();
                if let Some(e) = codes(&mut r, l, d, out, max)? {
                    return Ok(e);
                }
            }
            2 => {
                let nlen = get!(r.take(5)) as usize + 257;
                let ndist = get!(r.take(5)) as usize + 1;
                let ncode = get!(r.take(4)) as usize + 4;
                if nlen > 286 || ndist > 30 {
                    return bad("too many length or distance symbols");
                }
                let mut cl = [0u16; 19];
                for &o in BL_ORDER.iter().take(ncode) {
                    cl[o] = get!(r.take(3)) as u16;
                }
                let Ok(clh) = Huff::new(&cl, Kind::Codes) else {
                    return bad("invalid code lengths set");
                };
                let mut lens = vec![0u16; nlen + ndist];
                let mut have = 0;
                while have < nlen + ndist {
                    let sym = match get!(clh.decode(&mut r)) {
                        Code::Sym(s) => s,
                        Code::Invalid => 0,
                    };
                    if sym < 16 {
                        lens[have] = sym;
                        have += 1;
                        continue;
                    }
                    let (len, copy) = match sym {
                        16 => {
                            let c = get!(r.take(2)) as usize + 3;
                            if have == 0 {
                                return bad("invalid bit length repeat");
                            }
                            (lens[have - 1], c)
                        }
                        17 => (0, get!(r.take(3)) as usize + 3),
                        _ => (0, get!(r.take(7)) as usize + 11),
                    };
                    if have + copy > nlen + ndist {
                        return bad("invalid bit length repeat");
                    }
                    for _ in 0..copy {
                        lens[have] = len;
                        have += 1;
                    }
                }
                if lens[256] == 0 {
                    return bad("invalid code -- missing end-of-block");
                }
                let Ok(lh) = Huff::new(&lens[..nlen], Kind::Lens) else {
                    return bad("invalid literal/lengths set");
                };
                let Ok(dh) = Huff::new(&lens[nlen..], Kind::Dists) else {
                    return bad("invalid distances set");
                };
                if let Some(e) = codes(&mut r, &lh, &dh, out, max)? {
                    return Ok(e);
                }
            }
            _ => return bad("invalid block type"),
        }
        if last == 1 {
            r.byte_align();
            if !raw {
                let v = get!(r.take(32));
                let want = u32::from_be_bytes((v).to_le_bytes());
                if want != adler32(out) {
                    return bad("incorrect data check");
                }
            }
            return Ok(Inflated::End(r.pos - (r.bits / 8) as usize));
        }
    }
}

/// zlib's message for a bad literal/length or distance code. The zlib of
/// macOS, which Python links there, has a fast decoding loop that words
/// both as "invalid literal/length/distance code"; outside that loop it
/// uses zlib's own words. Observed on macOS CI (§412): a distance code
/// found with 10 bytes of input left came out as zlib's words, one with 52
/// left as the joined words, and the loop needs 258 bytes of output room as
/// zlib's own does. The input cut-off is taken as 16 bytes, between the two.
fn bad_code(r: &In, out: &[u8], max: Option<usize>, words: &'static str) -> &'static str {
    let room = max.map_or(usize::MAX, |m| m.saturating_sub(out.len()));
    if cfg!(target_os = "macos") && r.data.len() - r.pos >= 16 && room >= 258 {
        "invalid literal/length/distance code"
    } else {
        words
    }
}

/// One block's codes: None at its end, else how inflate stopped.
fn codes(r: &mut In, l: &Huff, d: &Huff, out: &mut Vec<u8>, max: Option<usize>)
         -> Result<Option<Inflated>, ZErr> {
    let full = |out: &Vec<u8>| max.is_some_and(|m| out.len() >= m);
    macro_rules! get {
        ($e:expr) => {
            match $e {
                Ok(v) => v,
                Err(Short) => return Ok(Some(Inflated::More)),
            }
        };
    }
    loop {
        let sym = match get!(l.decode(r)) {
            Code::Sym(s) => s as usize,
            Code::Invalid => return Err((-3, Some(bad_code(r, out, max, "invalid literal/length code")))),
        };
        if sym < 256 {
            if full(out) {
                return Ok(Some(Inflated::Full));
            }
            out.push(sym as u8);
            continue;
        }
        if sym == 256 {
            return Ok(None);
        }
        if sym > 285 {
            return Err((-3, Some(bad_code(r, out, max, "invalid literal/length code"))));
        }
        let k = sym - 257;
        let len = LBASE[k] as usize + get!(r.take(LEXT[k] as u32)) as usize;
        let ds = match get!(d.decode(r)) {
            Code::Sym(s) if s < 30 => s as usize,
            _ => return Err((-3, Some(bad_code(r, out, max, "invalid distance code")))),
        };
        let dist = DBASE[ds] as usize + get!(r.take(DEXT[ds] as u32)) as usize;
        if full(out) {
            return Ok(Some(Inflated::Full));
        }
        if dist > out.len() {
            return Err((-3, Some("invalid distance too far back")));
        }
        for _ in 0..len {
            if full(out) {
                return Ok(Some(Inflated::Full));
            }
            out.push(out[out.len() - dist]);
        }
    }
}

/// Python's message for a zlib error ("Error -3 while decompressing data:
/// incorrect header check").
pub fn message(e: ZErr) -> String {
    match e.1 {
        Some(m) => format!("Error {} while decompressing data: {m}", e.0),
        None => match e.0 {
            -5 => format!("Error {} while decompressing data: incomplete or truncated stream", e.0),
            _ => format!("Error {} while decompressing data", e.0),
        },
    }
}

/// zlib.decompress(data): the bytes, or zlib.error's message.
pub fn decompress(data: &[u8]) -> std::result::Result<Vec<u8>, String> {
    let (out, r) = inflate(data, false, None);
    match r {
        Ok(Inflated::End(_)) => Ok(out),
        Ok(_) => Err(message((-5, None))),
        Err(e) => Err(message(e)),
    }
}

/// zlib.decompressobj().decompress(data, max_length): the bytes, or
/// zlib.error's message.
pub fn decompress_max(data: &[u8], max_length: usize) -> std::result::Result<Vec<u8>, String> {
    let (out, r) = inflate(data, false, if max_length == 0 { None } else { Some(max_length) });
    match r {
        Ok(_) => Ok(out),
        Err(e) => Err(message(e)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trips() {
        assert_eq!(compress(b"", 6), [0x78, 0x9c, 3, 0, 0, 0, 0, 1]);
        let text: Vec<u8> = (0..100_000u32).map(|i| ((i * 7919) % 251 % 17) as u8 + b'a').collect();
        for level in [6, 9] {
            let z = compress(&text, level);
            assert_eq!(decompress(&z).unwrap(), text);
        }
        assert_eq!(crc32(b"IEND"), 0xAE42_6082);
    }
}
