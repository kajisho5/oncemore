//! Python's random.Random as far as the simulator uses it: the Mersenne
//! Twister (MT19937) seeded from an int as random.seed(int) seeds it, and
//! randint(a, b) as Python draws it (getrandbits of the range's bit length,
//! again while it is past the range). The parity cases seed both
//! implementations the same, so a script's random(n) gives the same numbers.

const N: usize = 624;
const M: usize = 397;

pub struct Random {
    mt: [u32; N],
    i: usize,
}

impl Random {
    /// random.Random(seed) for an int seed (its absolute value, in 32-bit words).
    pub fn new(seed: i64) -> Random {
        let mut a = seed.unsigned_abs();
        let mut key = Vec::new();
        loop {
            key.push(a as u32);
            a >>= 32;
            if a == 0 {
                break;
            }
        }
        Random::from_key(&key)
    }

    /// random.Random(seed) for a str seed (version 2: the text and its
    /// SHA-512 read as one big-endian int).
    pub fn from_str(seed: &str) -> Random {
        let mut bytes = seed.as_bytes().to_vec();
        bytes.extend_from_slice(&crate::sha512::digest(seed.as_bytes()));
        // (the int's 32-bit words, least significant first, high zero words left out)
        let mut key = vec![];
        let mut end = bytes.len();
        while end > 0 {
            let start = end.saturating_sub(4);
            let mut w = 0u32;
            for b in &bytes[start..end] {
                w = (w << 8) | *b as u32;
            }
            key.push(w);
            end = start;
        }
        while key.len() > 1 && *key.last().unwrap() == 0 {
            key.pop();
        }
        Random::from_key(&key)
    }

    fn from_key(key: &[u32]) -> Random {
        let mut r = Random { mt: [0; N], i: N };
        r.init_genrand(19650218);
        let (mut i, mut j) = (1usize, 0usize);
        let mut k = N.max(key.len());
        while k > 0 {
            let prev = r.mt[i - 1] ^ (r.mt[i - 1] >> 30);
            r.mt[i] = (r.mt[i] ^ prev.wrapping_mul(1664525))
                .wrapping_add(key[j])
                .wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= N {
                r.mt[0] = r.mt[N - 1];
                i = 1;
            }
            if j >= key.len() {
                j = 0;
            }
            k -= 1;
        }
        k = N - 1;
        while k > 0 {
            let prev = r.mt[i - 1] ^ (r.mt[i - 1] >> 30);
            r.mt[i] = (r.mt[i] ^ prev.wrapping_mul(1566083941)).wrapping_sub(i as u32);
            i += 1;
            if i >= N {
                r.mt[0] = r.mt[N - 1];
                i = 1;
            }
            k -= 1;
        }
        r.mt[0] = 0x8000_0000;
        r
    }

    fn init_genrand(&mut self, s: u32) {
        self.mt[0] = s;
        for i in 1..N {
            self.mt[i] = 1812433253u32
                .wrapping_mul(self.mt[i - 1] ^ (self.mt[i - 1] >> 30))
                .wrapping_add(i as u32);
        }
        self.i = N;
    }

    pub fn genrand_u32(&mut self) -> u32 {
        if self.i >= N {
            for k in 0..N {
                let y = (self.mt[k] & 0x8000_0000) | (self.mt[(k + 1) % N] & 0x7fff_ffff);
                let mut v = self.mt[(k + M) % N] ^ (y >> 1);
                if y & 1 != 0 {
                    v ^= 0x9908_b0df;
                }
                self.mt[k] = v;
            }
            self.i = 0;
        }
        let mut y = self.mt[self.i];
        self.i += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c_5680;
        y ^= (y << 15) & 0xefc6_0000;
        y ^= y >> 18;
        y
    }

    /// getrandbits(k) for k up to 32.
    pub fn getrandbits(&mut self, k: u32) -> u32 {
        if k == 0 {
            return 0;
        }
        self.genrand_u32() >> (32 - k)
    }

    /// randint(a, b) for a range of at most 2**32 numbers (b >= a).
    pub fn randint(&mut self, a: i64, b: i64) -> i64 {
        let n = (b - a + 1) as u64;
        let k = 64 - n.leading_zeros();
        let mut r = self.getrandbits(k) as u64;
        while r >= n {
            r = self.getrandbits(k) as u64;
        }
        a + r as i64
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn as_python() {
        // random.Random(5): [randint(1, 7) for _ in range(5)], then getrandbits(3)
        let mut r = Random::new(5);
        let v: Vec<i64> = (0..5).map(|_| r.randint(1, 7)).collect();
        assert_eq!(v, vec![5, 3, 6, 3, 7]);
        assert_eq!(r.getrandbits(3), 5);
    }
}
