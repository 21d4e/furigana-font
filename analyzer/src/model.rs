//! Reading the converted model file (tools/convert.py): the container, Mecari's node scorer (a flatbuffer with
//! Elias-Fano keys and quantized weights), and farmhash's Hash32 (the "mk" variant), which turns a feature string
//! into the fingerprint the keys hold.

use alloc::vec::Vec;

pub fn rd_u16(b: &[u8], o: usize) -> u16 {
    u16::from_le_bytes([b[o], b[o + 1]])
}
pub fn rd_u32(b: &[u8], o: usize) -> u32 {
    u32::from_le_bytes([b[o], b[o + 1], b[o + 2], b[o + 3]])
}
pub fn rd_u64(b: &[u8], o: usize) -> u64 {
    let mut x = [0u8; 8];
    x.copy_from_slice(&b[o..o + 8]);
    u64::from_le_bytes(x)
}

/// The sections of the converted file, by their 4-byte names.
pub fn section<'a>(file: &'a [u8], name: &[u8; 4]) -> Option<&'a [u8]> {
    if file.len() < 8 || &file[..4] != b"MRS1" {
        return None;
    }
    let n = rd_u32(file, 4) as usize;
    for i in 0..n {
        let e = 8 + 12 * i;
        if &file[e..e + 4] == name {
            let off = rd_u32(file, e + 4) as usize;
            let len = rd_u32(file, e + 8) as usize;
            return file.get(off..off + len);
        }
    }
    None
}

// --- flatbuffers (only what the node scorer needs) ---

pub fn fb_root(b: &[u8], o: usize) -> usize {
    o + rd_u32(b, o) as usize
}
pub fn fb_field(b: &[u8], t: usize, i: usize) -> Option<usize> {
    let vt = (t as i64 - rd_u32(b, t) as i32 as i64) as usize;
    let vl = rd_u16(b, vt) as usize;
    if 4 + 2 * i >= vl {
        return None;
    }
    let off = rd_u16(b, vt + 4 + 2 * i) as usize;
    if off == 0 {
        None
    } else {
        Some(t + off)
    }
}
pub fn fb_table(b: &[u8], t: usize, i: usize) -> Option<usize> {
    fb_field(b, t, i).map(|p| p + rd_u32(b, p) as usize)
}
pub fn fb_vec(b: &[u8], t: usize, i: usize) -> Option<(usize, usize)> {
    fb_field(b, t, i).map(|p| {
        let v = p + rd_u32(b, p) as usize;
        (v + 4, rd_u32(b, v) as usize)
    })
}
pub fn fb_u32(b: &[u8], t: usize, i: usize, default: u32) -> u32 {
    fb_field(b, t, i).map(|p| rd_u32(b, p)).unwrap_or(default)
}
pub fn fb_u8(b: &[u8], t: usize, i: usize, default: u8) -> u8 {
    fb_field(b, t, i).map(|p| b[p]).unwrap_or(default)
}

// --- Elias-Fano (gloop's elias_fano, versions 2 and 3: metadata varints, then the high bits, then the low bits) ---

fn varint(b: &[u8], o: &mut usize) -> u64 {
    let (mut r, mut s) = (0u64, 0);
    loop {
        let x = b[*o];
        *o += 1;
        r |= ((x & 0x7f) as u64) << s;
        s += 7;
        if x < 0x80 {
            return r;
        }
    }
}

/// A sorted list of u32 values; supports finding the rank of a value. The select-0 samples are built at load.
pub struct EliasFano<'a> {
    high: &'a [u8],
    low: &'a [u8],
    size: u32,
    width: u32,
    /// Bit position just after every 64th zero of `high` (zero number 64 k - 1), for select-0.
    zero_samples: Vec<u32>,
}

const ZS: u32 = 64;

impl<'a> EliasFano<'a> {
    pub fn new(b: &'a [u8]) -> Option<Self> {
        let mut p = 0;
        let version = varint(b, &mut p);
        if !(2..=3).contains(&version) {
            return None;
        }
        let _index = varint(b, &mut p);
        let size = varint(b, &mut p) as u32;
        let maxv = varint(b, &mut p);
        let width = varint(b, &mut p) as u32;
        let zero_bits = maxv >> width;
        let high_bytes = ((size as u64 + zero_bits + 1 + 7) / 8) as usize;
        let low_bytes = ((size as u64 * width as u64 + 7) / 8) as usize;
        let high = b.get(p..p + high_bytes)?;
        let low = b.get(p + high_bytes..p + high_bytes + low_bytes)?;
        let mut zero_samples = Vec::new();
        let mut zeros = 0u32;
        for (i, &byte) in high.iter().enumerate() {
            let mut z = !byte;
            while z != 0 {
                let bit = z.trailing_zeros();
                z &= z - 1;
                if zeros % ZS == ZS - 1 {
                    zero_samples.push(i as u32 * 8 + bit + 1);
                }
                zeros += 1;
            }
        }
        Some(EliasFano { high, low, size, width, zero_samples })
    }

    fn bit(&self, pos: u32) -> bool {
        (self.high[(pos >> 3) as usize] >> (pos & 7)) & 1 != 0
    }

    fn low_at(&self, i: u32) -> u32 {
        if self.width == 0 {
            return 0;
        }
        let bitpos = i as u64 * self.width as u64;
        let byte = (bitpos >> 3) as usize;
        let mut x = 0u64;
        for k in 0..8 {
            if byte + k < self.low.len() {
                x |= (self.low[byte + k] as u64) << (8 * k);
            }
        }
        ((x >> (bitpos & 7)) & ((1u64 << self.width) - 1)) as u32
    }

    /// Bit position just after the `n`-th zero (1-based); 0 for n = 0.
    fn after_zeros(&self, n: u32) -> u32 {
        if n == 0 {
            return 0;
        }
        let s = (n / ZS) as usize;
        let (mut pos, mut count) = if s == 0 { (0, 0) } else { (self.zero_samples[s - 1], s as u32 * ZS) };
        while count < n {
            if !self.bit(pos) {
                count += 1;
            }
            pos += 1;
        }
        pos
    }

    /// The index of `value` in the list, if it is there.
    pub fn rank_of(&self, value: u32) -> Option<u32> {
        let h = value >> self.width;
        let l = value & ((1u64 << self.width) - 1) as u32;
        let mut pos = self.after_zeros(h);
        if (pos as usize) >= self.high.len() * 8 {
            return None;
        }
        let mut i = pos - h;
        while i < self.size && self.bit(pos) {
            let x = self.low_at(i);
            if x == l {
                return Some(i);
            }
            if x > l {
                return None;
            }
            pos += 1;
            i += 1;
        }
        None
    }
}

// --- farmhash::farmhashmk::Hash32 ---

const C1: u32 = 0xcc9e2d51;
const C2: u32 = 0x1b873593;

fn fetch32(s: &[u8], o: usize) -> u32 {
    rd_u32(s, o)
}
fn rot(v: u32, s: u32) -> u32 {
    v.rotate_right(s)
}
fn fmix(mut h: u32) -> u32 {
    h ^= h >> 16;
    h = h.wrapping_mul(0x85ebca6b);
    h ^= h >> 13;
    h = h.wrapping_mul(0xc2b2ae35);
    h ^= h >> 16;
    h
}
fn mur(mut a: u32, mut h: u32) -> u32 {
    a = a.wrapping_mul(C1);
    a = rot(a, 17);
    a = a.wrapping_mul(C2);
    h ^= a;
    h = rot(h, 19);
    h.wrapping_mul(5).wrapping_add(0xe6546b64)
}

pub fn farmhash32(s: &[u8]) -> u32 {
    let len = s.len();
    let l = len as u32;
    if len <= 4 {
        let (mut b, mut c) = (0u32, 9u32);
        for &v in s {
            b = b.wrapping_mul(C1).wrapping_add(v as i8 as i32 as u32);
            c ^= b;
        }
        return fmix(mur(b, mur(l, c)));
    }
    if len <= 12 {
        let (mut a, mut b, mut c) = (l, l.wrapping_mul(5), 9u32);
        let d = b;
        a = a.wrapping_add(fetch32(s, 0));
        b = b.wrapping_add(fetch32(s, len - 4));
        c = c.wrapping_add(fetch32(s, (len >> 1) & 4));
        return fmix(mur(c, mur(b, mur(a, d))));
    }
    if len <= 24 {
        let mut a = fetch32(s, (len >> 1) - 4);
        let b = fetch32(s, 4);
        let c = fetch32(s, len - 8);
        let d = fetch32(s, len >> 1);
        let e = fetch32(s, 0);
        let f = fetch32(s, len - 4);
        let mut h = d.wrapping_mul(C1).wrapping_add(l);
        a = rot(a, 12).wrapping_add(f);
        h = mur(c, h).wrapping_add(a);
        a = rot(a, 3).wrapping_add(c);
        h = mur(e, h).wrapping_add(a);
        a = rot(a.wrapping_add(f), 12).wrapping_add(d);
        h = mur(b, h).wrapping_add(a);
        return fmix(h);
    }
    let mut h = l;
    let mut g = C1.wrapping_mul(l);
    let mut f = g;
    let a0 = rot(fetch32(s, len - 4).wrapping_mul(C1), 17).wrapping_mul(C2);
    let a1 = rot(fetch32(s, len - 8).wrapping_mul(C1), 17).wrapping_mul(C2);
    let a2 = rot(fetch32(s, len - 16).wrapping_mul(C1), 17).wrapping_mul(C2);
    let a3 = rot(fetch32(s, len - 12).wrapping_mul(C1), 17).wrapping_mul(C2);
    let a4 = rot(fetch32(s, len - 20).wrapping_mul(C1), 17).wrapping_mul(C2);
    h ^= a0;
    h = rot(h, 19).wrapping_mul(5).wrapping_add(0xe6546b64);
    h ^= a2;
    h = rot(h, 19).wrapping_mul(5).wrapping_add(0xe6546b64);
    g ^= a1;
    g = rot(g, 19).wrapping_mul(5).wrapping_add(0xe6546b64);
    g ^= a3;
    g = rot(g, 19).wrapping_mul(5).wrapping_add(0xe6546b64);
    f = f.wrapping_add(a4);
    f = rot(f, 19).wrapping_add(113);
    let mut iters = (len - 1) / 20;
    let mut o = 0;
    loop {
        let a = fetch32(s, o);
        let b = fetch32(s, o + 4);
        let c = fetch32(s, o + 8);
        let d = fetch32(s, o + 12);
        let e = fetch32(s, o + 16);
        h = h.wrapping_add(a);
        g = g.wrapping_add(b);
        f = f.wrapping_add(c);
        h = mur(d, h).wrapping_add(e);
        g = mur(c, g).wrapping_add(a);
        f = mur(b.wrapping_add(e.wrapping_mul(C1)), f).wrapping_add(d);
        f = f.wrapping_add(g);
        g = g.wrapping_add(f);
        o += 20;
        iters -= 1;
        if iters == 0 {
            break;
        }
    }
    g = rot(g, 11).wrapping_mul(C1);
    g = rot(g, 17).wrapping_mul(C1);
    f = rot(f, 11).wrapping_mul(C1);
    f = rot(f, 17).wrapping_mul(C1);
    h = rot(h.wrapping_add(g), 19);
    h = h.wrapping_mul(5).wrapping_add(0xe6546b64);
    h = rot(h, 17).wrapping_mul(C1);
    h = rot(h.wrapping_add(f), 19);
    h = h.wrapping_mul(5).wrapping_add(0xe6546b64);
    rot(h, 17).wrapping_mul(C1)
}

// --- the node scorer ---

pub struct Scorer<'a> {
    pub left_context_width: u32,
    pub version: u32,
    keys: EliasFano<'a>,
    codebook: [f32; 256],
    indices: &'a [u8],
}

impl<'a> Scorer<'a> {
    /// `b` is JapaneseFeatureExtractorData (a flatbuffer).
    pub fn new(b: &'a [u8]) -> Option<Self> {
        let r = fb_root(b, 0);
        let cfg = fb_table(b, r, 0)?;
        let idx = fb_table(b, r, 1)?;
        let left_context_width = fb_u32(b, cfg, 0, 0);
        let version = fb_u32(b, cfg, 2, 0);
        if fb_u8(b, idx, 3, 0) != 0 {
            return None; // only FARMHASH32 fingerprints
        }
        if fb_u8(b, idx, 1, 0) != 2 {
            return None; // only FeatureWeightsQuantizedFixed8
        }
        let (ks, kn) = fb_vec(b, idx, 0)?;
        let keys = EliasFano::new(&b[ks..ks + kn])?;
        let w = fb_table(b, idx, 2)?;
        let (cs, cn) = fb_vec(b, w, 0)?;
        let (is, inn) = fb_vec(b, w, 1)?;
        if cn != 256 || inn != keys.size as usize {
            return None;
        }
        let mut codebook = [0f32; 256];
        for (i, c) in codebook.iter_mut().enumerate() {
            *c = f32::from_bits(rd_u32(b, cs + 4 * i));
        }
        Some(Scorer { left_context_width, version, keys, codebook, indices: &b[is..is + inn] })
    }

    pub fn id(&self, key: &[u8]) -> Option<u32> {
        self.keys.rank_of(farmhash32(key))
    }

    pub fn weight(&self, id: u32) -> f32 {
        self.codebook[self.indices[id as usize] as usize]
    }
}
