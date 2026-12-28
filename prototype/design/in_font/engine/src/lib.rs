//! A one-layer Transformer (nets.py: Small) for a font. Weights are 8-bit, those of the readings 4-bit, one scale per row; sums are 32-bit whole numbers.
//! What depends on one character only is not worked out here but looked up: export.py stores, for every character, its key and its
//! value, and for every kanji its query and its own numbers, already multiplied by the matrices. exp() is a table, too.
//!
//! The interface is that of analyzer/ (Analyzer, Token, Part), so wasm/src/lib.rs draws the ruby without a change.
#![cfg_attr(not(feature = "std"), no_std)]
extern crate alloc;
use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;

pub struct Part {
    pub pron: String,
    pub spelling: String,
}
pub struct Token {
    pub surface: String,
    pub parts: Vec<Part>,
    pub begin: u32,
    pub end: u32,
}
/// What a kanji shows: a reading, over how many kanji it lies, or nothing.
#[derive(Clone, PartialEq, Debug)]
pub enum Label {
    None,          // no kanji
    Bare,          // no ruby
    Under,         // under the ruby of the kanji before
    Read(u32, u8), // the pair's number, and over how many kanji
}

/// Rows of 8-bit weights, each with its scale.
#[derive(Clone, Copy)]
struct Rows<'a> {
    w: &'a [i8],
    scale: &'a [u8],
    n: usize,
}
fn u32_at(b: &[u8], i: usize) -> u32 {
    u32::from_le_bytes([b[4 * i], b[4 * i + 1], b[4 * i + 2], b[4 * i + 3]])
}
fn f32_at(b: &[u8], i: usize) -> f32 {
    f32::from_bits(u32_at(b, i))
}
fn u16_at(b: &[u8], i: usize) -> usize {
    b[2 * i] as usize | (b[2 * i + 1] as usize) << 8
}
impl<'a> Rows<'a> {
    fn row(&self, i: usize) -> (&'a [i8], f32) {
        (&self.w[i * self.n..(i + 1) * self.n], f32_at(self.scale, i))
    }
    /// out[i] += row i * x
    fn mul(&self, x: &Quant, out: &mut [f32]) {
        for (i, o) in out.iter_mut().enumerate() {
            let (w, s) = self.row(i);
            *o += dot(w, &x.v) as f32 * (s * x.s);
        }
    }
}
fn dot(a: &[i8], b: &[i32]) -> i32 {
    let mut sum = 0i32;
    for (p, q) in a.chunks_exact(8).zip(b.chunks_exact(8)) {
        sum += p[0] as i32 * q[0] + p[1] as i32 * q[1] + p[2] as i32 * q[2] + p[3] as i32 * q[3]
            + p[4] as i32 * q[4] + p[5] as i32 * q[5] + p[6] as i32 * q[6] + p[7] as i32 * q[7];
    }
    sum
}
/// The same with two 4-bit weights in a byte, the first in the low half.
fn dot4(a: &[i8], b: &[i32]) -> i32 {
    let mut sum = 0i32;
    for (p, q) in a.chunks_exact(4).zip(b.chunks_exact(8)) {
        sum += (p[0] << 4 >> 4) as i32 * q[0] + (p[0] >> 4) as i32 * q[1] + (p[1] << 4 >> 4) as i32 * q[2] + (p[1] >> 4) as i32 * q[3]
            + (p[2] << 4 >> 4) as i32 * q[4] + (p[2] >> 4) as i32 * q[5] + (p[3] << 4 >> 4) as i32 * q[6] + (p[3] >> 4) as i32 * q[7];
    }
    sum
}
/// Numbers worked out from the text, as 8-bit whole numbers times one scale.
struct Quant {
    v: Vec<i32>,
    s: f32,
}
impl Quant {
    fn new(n: usize) -> Self {
        Quant { v: vec![0; n], s: 0.0 }
    }
    fn set(&mut self, x: &[f32]) {
        let mut top = 1e-9f32;
        for &a in x {
            let a = if a < 0.0 { -a } else { a };
            if a > top {
                top = a;
            }
        }
        self.s = top / 127.0;
        let inv = 127.0 / top;
        for (o, &a) in self.v.iter_mut().zip(x) {
            let a = a * inv;
            *o = (if a < 0.0 { a - 0.5 } else { a + 0.5 }) as i32;
        }
    }
}

pub struct Analyzer<'a> {
    size: usize,
    k: usize,
    heads: usize,
    see: usize,
    chars: usize,
    cut: f32,
    cps: &'a [u8],
    kanji: &'a [u8],    // per character: its number among the kanji, or 0xFFFF
    first: &'a [u8],    // per kanji: its first pair; one more at the end
    kana_at: &'a [u8],  // per pair: where its kana start; one more at the end
    kana: &'a [u8],
    span: &'a [u8],     // per pair: over how many kanji; 0 = under the kanji before
    bias: &'a [u8],
    exp: &'a [u8],
    at: &'a [u8],       // the parts of query and own numbers that every kanji shares, then the biases of the layers
    key: Rows<'a>, value: Rows<'a>, key_at: Rows<'a>, value_at: Rows<'a>, query: Rows<'a>, own: Rows<'a>,
    o: Rows<'a>, a: Rows<'a>, b: Rows<'a>, last: Rows<'a>, out: Rows<'a>,
}

impl<'a> Analyzer<'a> {
    pub fn new(f: &'a [u8]) -> Option<Self> {
        if f.len() < 64 || &f[..4] != b"TFM1" {
            return None;
        }
        let h = |i: usize| u32_at(f, i) as usize;
        let sec = |i: usize| &f[h(16 + 2 * i)..h(16 + 2 * i) + h(17 + 2 * i)];
        let (chars, size, k) = (h(1), h(2), h(3));
        let rows = |i: usize, n: usize| {
            let b = sec(i);
            Rows { w: unsafe { core::slice::from_raw_parts(b.as_ptr() as *const i8, b.len()) }, scale: sec(i + 1), n }
        };
        Some(Analyzer {
            size, k, heads: h(4), see: h(5), chars, cut: f32::from_bits(h(6) as u32),
            cps: sec(0), kanji: sec(1), first: sec(2), kana_at: sec(3), kana: sec(4), span: sec(5), bias: sec(6), exp: sec(7), at: sec(8),
            key: rows(9, size), value: rows(11, size), key_at: rows(13, size), value_at: rows(15, size), query: rows(17, size), own: rows(19, size),
            o: rows(21, size), a: rows(23, size), b: rows(25, 2 * size), last: rows(27, size), out: rows(29, k / 2),
        })
    }
    /// 1 = a character the network does not know; 0 stands for "nothing there"
    fn number(&self, c: u32) -> usize {
        let (mut lo, mut hi) = (0, self.chars);
        while lo < hi {
            let m = (lo + hi) / 2;
            let x = u32_at(self.cps, m);
            if x == c {
                return m + 2;
            } else if x < c {
                lo = m + 1;
            } else {
                hi = m;
            }
        }
        1
    }
    /// e to the power of -d, d >= 0, from a table with 16 steps for each 1
    fn exp_minus(&self, d: f32) -> f32 {
        let x = d * 16.0;
        if x >= 255.0 {
            return 0.0;
        }
        let i = x as usize;
        let (a, b) = (f32_at(self.exp, i), f32_at(self.exp, i + 1));
        a + (b - a) * (x - i as f32)
    }
    /// The scores as shares of their exponentials: the largest, and where.
    fn shares(&self, s: &mut [f32]) -> (f32, usize) {
        let mut at = 0;
        for (i, &x) in s.iter().enumerate() {
            if x > s[at] {
                at = i;
            }
        }
        let top = s[at];
        let mut sum = 0.0;
        for x in s.iter_mut() {
            *x = self.exp_minus(top - *x);
            sum += *x;
        }
        let inv = 1.0 / sum;
        for x in s.iter_mut() {
            *x *= inv;
        }
        (s[at], at)
    }
    /// The best reading of the kanji `me`, and how sure it is. near: the kanji and what stands around it.
    fn read(&self, me: usize, near: &[usize], w: &mut Work) -> (usize, f32) {
        let (n, part) = (self.size, self.size / self.heads);
        // the query: looked up
        let (q, s) = self.query.row(me);
        for i in 0..n {
            w.x[i] = q[i] as f32 * s + f32_at(self.at, i);
        }
        w.q.set(&w.x);
        w.z.fill(0.0);
        for h in 0..self.heads {
            let r = h * part..(h + 1) * part;
            for (j, &c) in near.iter().enumerate() {
                let ((k, s), (p, t)) = (self.key.row(c), self.key_at.row(j));
                w.att[j] = (dot(&k[r.clone()], &w.q.v[r.clone()]) as f32 * s + dot(&p[r.clone()], &w.q.v[r.clone()]) as f32 * t) * w.q.s;
            }
            self.shares(&mut w.att[..near.len()]);
            for (j, &c) in near.iter().enumerate() {
                let g = w.att[j];
                if g < 0.002 {
                    continue; // changes nothing
                }
                let ((v, s), (p, t)) = (self.value.row(c), self.value_at.row(j));
                let (s, t) = (s * g, t * g);
                for i in r.clone() {
                    w.z[i] += v[i] as f32 * s + p[i] as f32 * t;
                }
            }
        }
        // the kanji's own numbers (looked up) + what it took from the others
        let (x, s) = self.own.row(me);
        for i in 0..n {
            w.x[i] = x[i] as f32 * s + f32_at(self.at, n + i);
        }
        w.q.set(&w.z);
        self.o.mul(&w.q, &mut w.x);
        w.q.set(&w.x);
        for i in 0..2 * n {
            w.mid[i] = f32_at(self.at, 2 * n + i);
        }
        self.a.mul(&w.q, &mut w.mid);
        positive(&mut w.mid);
        w.wide.set(&w.mid);
        self.b.mul(&w.wide, &mut w.x);
        w.q.set(&w.x);
        for i in 0..self.k {
            w.last[i] = f32_at(self.at, 4 * n + i);
        }
        self.last.mul(&w.q, &mut w.last);
        positive(&mut w.last);
        w.k.set(&w.last);
        let (from, to) = (u32_at(self.first, me) as usize, u32_at(self.first, me + 1) as usize);
        for p in from..to {
            let (o, s) = self.out.row(p);
            w.score[p - from] = dot4(o, &w.k.v) as f32 * (s * w.k.s) + f32_at(self.bias, p);
        }
        let (sure, at) = self.shares(&mut w.score[..to - from]);
        (from + at, sure)
    }
    /// The best reading of one kanji and how sure it is, for comparing with the network as it was trained. win: characters, 0 = nothing there.
    pub fn one(&self, own: u32, near: &[u32]) -> (&'a str, u8, f32) {
        let id = |c: u32| if c == 0 { 0 } else { self.number(c) };
        let me = if id(own) > 1 { u16_at(self.kanji, id(own)) } else { 0xFFFF };
        if me == 0xFFFF {
            return ("", 1, 0.0); // a kanji it does not know
        }
        let ids: Vec<usize> = core::iter::once(&own).chain(near).map(|&c| id(c)).collect();
        let (p, sure) = self.read(me, &ids, &mut Work::new(self));
        (self.kana(p as u32), self.span[p], sure)
    }
    /// What each character shows, a whole word's reading spread over its kanji, and two kanji with ruby on both or on neither.
    pub fn labels(&self, text: &[u32]) -> Vec<Label> {
        let ids: Vec<usize> = text.iter().map(|&c| self.number(c)).collect();
        let mut w = Work::new(self);
        let mut near: Vec<usize> = Vec::with_capacity(2 * self.see + 1);
        let n = text.len();
        let mut out: Vec<Label> = Vec::with_capacity(n);
        for i in 0..n {
            if !is_han(text[i]) {
                out.push(Label::None);
                continue;
            }
            let me = if ids[i] > 1 { u16_at(self.kanji, ids[i]) } else { 0xFFFF };
            if me == 0xFFFF {
                out.push(Label::Bare);
                continue;
            }
            near.clear();
            near.push(ids[i]);
            near.extend((1..=self.see).map(|d| if i >= d { ids[i - d] } else { 0 }));
            near.extend((1..=self.see).map(|d| if i + d < n { ids[i + d] } else { 0 }));
            let (p, sure) = self.read(me, &near, &mut w);
            out.push(if sure <= self.cut {
                Label::Bare
            } else if self.span[p] == 0 {
                Label::Under
            } else {
                Label::Read(p as u32, self.span[p])
            });
        }
        let mut i = 0;
        while i < n {
            if let Label::Read(_, s) = out[i] {
                let e = i + s as usize;
                if s > 1 {
                    if e <= n && out[i + 1..e].iter().all(|l| *l != Label::None) {
                        out[i + 1..e].fill(Label::Under);
                        i = e;
                        continue;
                    }
                    out[i] = Label::Bare;
                }
            }
            i += 1;
        }
        let mut i = 0;
        while i < n {
            let mut e = i;
            while e < n && out[e] != Label::None {
                e += 1;
            }
            if e == i + 2 {
                for (a, b) in [(i, i + 1), (i + 1, i)] {
                    if matches!(out[a], Label::Read(..)) && out[b] == Label::Bare {
                        out[a] = Label::Bare;
                    }
                }
            }
            i = core::cmp::max(e, i + 1);
        }
        out
    }
    pub fn kana(&self, p: u32) -> &'a str {
        let p = p as usize;
        core::str::from_utf8(&self.kana[u32_at(self.kana_at, p) as usize..u32_at(self.kana_at, p + 1) as usize]).unwrap_or("")
    }
    pub fn analyze(&self, input: &str) -> Vec<Token> {
        let text: Vec<u32> = input.chars().map(|c| c as u32).collect();
        let labels = self.labels(&text);
        let mut out = Vec::new();
        for (i, l) in labels.iter().enumerate() {
            if let Label::Read(p, s) = l {
                let e = i + *s as usize;
                let surface: String = text[i..e].iter().filter_map(|&c| char::from_u32(c)).collect();
                out.push(Token { parts: vec![Part { pron: self.kana(*p).into(), spelling: surface.clone() }], surface, begin: i as u32, end: e as u32 });
            }
        }
        out
    }
}
fn positive(x: &mut [f32]) {
    for a in x.iter_mut() {
        if *a < 0.0 {
            *a = 0.0;
        }
    }
}
fn is_han(c: u32) -> bool {
    matches!(c, 0x4E00..=0x9FFF | 0x3400..=0x4DBF | 0x3005)
}
/// Room to work in, taken once for a text.
struct Work {
    q: Quant, wide: Quant, k: Quant,
    x: Vec<f32>, z: Vec<f32>, mid: Vec<f32>, last: Vec<f32>, att: Vec<f32>, score: Vec<f32>,
}
impl Work {
    fn new(a: &Analyzer) -> Self {
        let n = a.size;
        Work {
            q: Quant::new(n), wide: Quant::new(2 * n), k: Quant::new(a.k),
            x: vec![0.0; n], z: vec![0.0; n], mid: vec![0.0; 2 * n], last: vec![0.0; a.k], att: vec![0.0; 2 * a.see + 1], score: vec![0.0; 32],
        }
    }
}
