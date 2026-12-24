//! mecari-rs in HarfBuzz's Wasm shaper: shapes the text with the font's OpenType tables, then puts the readings
//! mecari-rs finds above the kanji, digits and symbols, as ruby glyphs.
//!
//! The font holds: 'Wasm' (this module), 'Mrs ' (the model, tools/convert.py's output) and 'Rby ' (a map from
//! kana to the font's ruby glyphs, which tools/make_font.py draws half size, raised above the line, in several
//! widths: u32 kana count n, u32 width count m, m u32 widths in percent (the first 100), then n records of u32
//! codepoint and m u32 glyphs).
//!
//! HarfBuzz does not run a module that exports malloc and free, or that has a start function; this one exports
//! only `shape` and its memory. The allocator works in a fixed arena inside the module's initial memory, so the
//! module never grows its memory (HarfBuzz keeps its own heap, where it copies the tables, at the end of it).
#![no_std]
extern crate alloc;

use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;
use mecari_rs::Analyzer;
use talc::{ClaimOnOom, Span, Talc, Talck};

const ARENA_SIZE: usize = 24 << 20;
static mut ARENA: [u8; ARENA_SIZE] = [0; ARENA_SIZE];
// HarfBuzz runs an instance on one thread at a time.
#[global_allocator]
static ALLOCATOR: Talck<talc::locking::AssumeUnlockable, ClaimOnOom> =
    Talc::new(unsafe { ClaimOnOom::new(Span::from_array(core::ptr::addr_of!(ARENA).cast_mut())) }).lock();

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    core::arch::wasm32::unreachable()
}

#[repr(C)]
struct Blob {
    length: u32,
    data: *const u8,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct Info {
    codepoint: u32,
    mask: u32,
    cluster: u32,
    var1: u32,
    var2: u32,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct Pos {
    x_advance: i32,
    y_advance: i32,
    x_offset: i32,
    y_offset: i32,
    var: u32,
}
#[repr(C)]
struct Contents {
    length: u32,
    info: *mut Info,
    pos: *mut Pos,
}

#[link(wasm_import_module = "env")]
extern "C" {
    fn buffer_copy_contents(buffer: u32, c: *mut Contents) -> i32;
    fn buffer_set_contents(buffer: u32, c: *const Contents) -> i32;
    fn buffer_contents_free(c: *mut Contents);
    fn shape_with(font: u32, buffer: u32, features: u32, n: u32, shaper: *const u8) -> i32;
    fn font_get_face(font: u32) -> u32;
    fn face_copy_table(face: u32, tag: u32, blob: *mut Blob) -> i32;
    fn font_get_glyph_h_advance(font: u32, glyph: u32) -> i32;
}

const fn tag(t: &[u8; 4]) -> u32 {
    (t[0] as u32) << 24 | (t[1] as u32) << 16 | (t[2] as u32) << 8 | t[3] as u32
}

struct State {
    analyzer: Analyzer<'static>,
    ruby: &'static [u8],
}
static mut STATE: Option<State> = None;
static mut BROKEN: bool = false;

/// Copies a table into the instance; it stays there for the instance's life.
unsafe fn table(face: u32, t: &[u8; 4]) -> Option<&'static [u8]> {
    let mut b = Blob { length: 0, data: core::ptr::null() };
    if face_copy_table(face, tag(t), &mut b) == 0 || b.length == 0 {
        return None;
    }
    Some(core::slice::from_raw_parts(b.data, b.length as usize))
}

unsafe fn state(font: u32) -> Option<&'static State> {
    let st = &mut *core::ptr::addr_of_mut!(STATE);
    if st.is_none() && !BROKEN {
        let face = font_get_face(font);
        let loaded = (|| {
            let model = table(face, b"Mrs ")?;
            let ruby = table(face, b"Rby ")?;
            Some(State { analyzer: Analyzer::new(model)?, ruby })
        })();
        match loaded {
            Some(s) => *st = Some(s),
            None => BROKEN = true,
        }
    }
    st.as_ref()
}

fn rd32(map: &[u8], o: usize) -> u32 {
    u32::from_le_bytes([map[o], map[o + 1], map[o + 2], map[o + 3]])
}
/// The number of ruby widths in 'Rby '.
fn ruby_levels(map: &[u8]) -> usize {
    rd32(map, 4) as usize
}
/// The ruby glyph for a kana in width `level` (0: full), or 0.
fn ruby_glyph(map: &[u8], cp: u32, level: usize) -> u32 {
    let (n, m) = (rd32(map, 0) as usize, ruby_levels(map));
    let base = 8 + 4 * m;
    let rec = 4 * (1 + m);
    // the records are sorted by code point
    let (mut lo, mut hi) = (0, n);
    while lo < hi {
        let mid = (lo + hi) / 2;
        let c = rd32(map, base + rec * mid);
        if c == cp {
            return rd32(map, base + rec * mid + 4 + 4 * level);
        } else if c < cp {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    0
}

/// The characters that take a reading: all but kana and white space, so kanji, digits (14 じゅうよん), symbols
/// (％ ぱーせんと) and Latin letters (WTO だぶりゅーてぃーおー). Punctuation reads as a pause and gets none.
fn is_kanji(c: u32) -> bool {
    !matches!(c, 0x3041..=0x309F | 0x30A0..=0x30FF | 0x31F0..=0x31FF | 0xFF66..=0xFF9F | 0x20 | 0x3000 | 0x09..=0x0D)
}
/// Digits and symbols that are not kanji: 0-9, ０-９, ½, ², %, ＝, −, $ and the like. They get no reading of their
/// own (a long reading over a narrow digit is what spreads the text out); letters, kanji and 々 〆 〇 still do.
fn is_digit_or_symbol(c: u32) -> bool {
    match c {
        0x41..=0x5A | 0x61..=0x7A | 0xFF21..=0xFF3A | 0xFF41..=0xFF5A => false,
        0x21..=0x7E | 0xA1..=0xBF | 0xD7 | 0xF7 | 0xFF01..=0xFF5E | 0xFFE0..=0xFFEE => true,
        0x2000..=0x2BFF => true, // punctuation, super/subscripts, currency, number forms, arrows, math, shapes
        0x3000..=0x3004 | 0x3008..=0x303F => true, // CJK punctuation (but 々 〆 〇)
        _ if is_picture(c) => true,
        _ => false,
    }
}
/// Emoji and other pictures.
fn is_picture(c: u32) -> bool {
    (0x1F000..=0x1FBFF).contains(&c)
}
/// Characters that take a reading: not kana, not white space, not a digit or a symbol, nor what only picks a shape of
/// the character before it (❤ and U+FE0F, the tags of a flag).
fn takes_ruby(c: u32) -> bool {
    is_kanji(c) && !is_digit_or_symbol(c) && !matches!(c, 0xFE00..=0xFE0F | 0xE0000..=0xE01EF)
}
fn is_latin_letter(c: u32) -> bool {
    matches!(c, 0x41..=0x5A | 0x61..=0x7A | 0xFF21..=0xFF3A | 0xFF41..=0xFF5A)
}
fn hira(c: u32) -> u32 {
    if (0x30A1..=0x30F6).contains(&c) { c - 0x60 } else { c }
}

/// Characters a reading may reach over: kana, the prolonged sound mark and punctuation.
fn may_overhang(c: u32) -> bool {
    matches!(c, 0x3041..=0x309F | 0x30A0..=0x30FF | 0x3001..=0x3003 | 0x3008..=0x3011 | 0x3014..=0x301F
        | 0xFF01 | 0xFF08 | 0xFF09 | 0xFF0C | 0xFF0E | 0xFF1A | 0xFF1B | 0xFF1F | 0xFF5E | 0xFF61..=0xFF65)
}

/// A reading to draw: over the characters [begin, end) of the text.
struct Ruby {
    begin: usize,
    end: usize,
    kana: Vec<u32>,
}

/// The kana of a pronunciation, without Mecari's symbols (∅, sil-*), spaces and unknown readings.
fn kana_of(p: &str) -> Vec<u32> {
    if p.starts_with("sil-") || p == "*" {
        return Vec::new();
    }
    p.chars().map(|c| c as u32).filter(|&c| (0x3041..=0x3096).contains(&c) || c == 0x30FC).collect()
}

/// Splits a reading over a word's runs of kanji, at the kana the word spells out (抱き上げ だきあげ: 抱 だ, 上 あ):
/// `cut[i]` is where the reading of run i starts. Runs alternate, kanji or not; a run that is not kanji must
/// match the reading as it is. The first split that fits (each kanji run reading at least one kana) wins.
fn split(runs: &[(usize, usize, bool)], base: &[u32], kana: &[u32], r: usize, k: usize, cut: &mut Vec<usize>) -> bool {
    if r == runs.len() {
        return k == kana.len();
    }
    let (b, e, kanji) = runs[r];
    cut.push(k);
    if !kanji {
        let m = e - b;
        if k + m <= kana.len() && (0..m).all(|i| hira(base[b + i]) == kana[k + i]) && split(runs, base, kana, r + 1, k + m, cut) {
            return true;
        }
    } else {
        for m in 1..=kana.len().saturating_sub(k) {
            if split(runs, base, kana, r + 1, k + m, cut) {
                return true;
            }
        }
    }
    cut.pop();
    false
}

/// Ruby over the kanji of a word: each run of kanji gets its part of the reading, where the word's kana show
/// where the parts end; otherwise the word's kanji, from first to last, get the whole reading but for the kana
/// it spells out at either end.
fn push_ruby(out: &mut Vec<Ruby>, base: &[u32], at: usize, kana: Vec<u32>) {
    if kana.is_empty() || !base.iter().any(|&c| takes_ruby(c)) {
        return;
    }
    let mut runs: Vec<(usize, usize, bool)> = Vec::new();
    for (i, &c) in base.iter().enumerate() {
        let k = is_kanji(c);
        match runs.last_mut() {
            Some(r) if r.2 == k => r.1 = i + 1,
            _ => runs.push((i, i + 1, k)),
        }
    }
    let mut cut = Vec::new();
    if runs.len() <= 8 && split(&runs, base, &kana, 0, 0, &mut cut) {
        cut.push(kana.len());
        for (i, &(b, e, kanji)) in runs.iter().enumerate() {
            if kanji && base[b..e].iter().any(|&c| takes_ruby(c)) {
                out.push(Ruby { begin: at + b, end: at + e, kana: kana[cut[i]..cut[i + 1]].to_vec() });
            }
        }
        return;
    }
    let (mut b, mut e, mut kb, mut ke) = (0, base.len(), 0, kana.len());
    while b < e && kb < ke && !is_kanji(base[b]) && hira(base[b]) == kana[kb] {
        b += 1;
        kb += 1;
    }
    while e > b && ke > kb && !is_kanji(base[e - 1]) && hira(base[e - 1]) == kana[ke - 1] {
        e -= 1;
        ke -= 1;
    }
    if b < e && kb < ke && base[b..e].iter().any(|&c| takes_ruby(c)) {
        out.push(Ruby { begin: at + b, end: at + e, kana: kana[kb..ke].to_vec() });
    }
}

/// The readings of a text, one per word (or per part of a word, where the dictionary spells the parts out).
fn readings(an: &Analyzer, text: &str, n: usize) -> Vec<Ruby> {
    let mut out = Vec::new();
    // Each word says where it is in the text: the analyzer drops the white space between words, and normalizing
    // can change the number of characters (ｶﾞ ガ, ㍻ 平成).
    let tokens = an.analyze(text);
    let mut next = 0;
    while next < tokens.len() {
        let t = &tokens[next];
        // One character can hold several words (㍿ 株式 会社, ㋀ 1 月): their readings go over it together. Only the last
        // of them ends after the character; the others end where they begin.
        let first = next;
        let mut end = t.end;
        next += 1;
        while next < tokens.len() && (tokens[next].begin < end || end <= t.begin) {
            end = core::cmp::max(end, tokens[next].end);
            next += 1;
        }
        if next - first > 1 {
            let run = &tokens[first..next];
            let kana: Vec<u32> = run.iter().flat_map(|t| &t.parts).flat_map(|p| kana_of(&p.pron)).collect();
            // ⑴ and ⒈ are digits and symbols alone: no ruby
            let letters = run.iter().any(|t| t.surface.chars().any(|c| takes_ruby(c as u32)));
            if end > t.begin && end as usize <= n && letters && !kana.is_empty() {
                out.push(Ruby { begin: t.begin as usize, end: end as usize, kana });
            }
            continue;
        }
        let base: Vec<u32> = t.surface.chars().map(|c| c as u32).collect();
        let len = base.len();
        let at = t.begin as usize;
        if t.end as usize > n || t.end <= t.begin {
            continue;
        }
        if t.end as usize - at != len {
            // the word's characters are not the text's one for one: its whole reading over all of them
            let mut kana = Vec::new();
            for p in &t.parts {
                kana.extend(kana_of(&p.pron));
            }
            if !kana.is_empty() && base.iter().any(|&c| takes_ruby(c)) {
                out.push(Ruby { begin: at, end: t.end as usize, kana });
            }
            continue;
        }
        // A word with digits or symbols in it (100万, 12:00p.m., １日): the digits get no reading. Where the last parts
        // spell the end of the word (万 of 100万), only they are read, over those characters; where nothing but
        // letters would be read (p.m. of 12:00p.m.), the word gets no reading; otherwise its whole reading stays.
        if base.iter().any(|&c| is_digit_or_symbol(c)) {
            if !base.iter().any(|&c| takes_ruby(c) && !is_latin_letter(c)) {
                continue;
            }
            let mut k = len;
            let mut kana = Vec::new();
            for p in t.parts.iter().rev() {
                let sp: Vec<u32> = p.spelling.chars().map(|c| c as u32).collect();
                if sp.is_empty() || sp.len() > k || base[k - sp.len()..k] != sp[..] || sp.iter().any(|&c| is_digit_or_symbol(c)) {
                    break;
                }
                k -= sp.len();
                let mut pk = kana_of(&p.pron);
                pk.extend(kana);
                kana = pk;
                if base[..k].iter().all(|&c| is_digit_or_symbol(c) || c == 0x20 || c == 0x3000) {
                    break;
                }
            }
            if k < len && base[..k].iter().all(|&c| is_digit_or_symbol(c) || c == 0x20 || c == 0x3000) {
                push_ruby(&mut out, &base[k..], at + k, kana);
                continue;
            }
            // the other way round: a word that starts with kanji the first part spells (平 of 平31.4.30, へいせい of
            // 平成) and is digits and symbols after them
            let lead = base.iter().take_while(|&&c| !is_digit_or_symbol(c)).count();
            if let Some(p) = t.parts.first() {
                let sp: Vec<u32> = p.spelling.chars().map(|c| c as u32).collect();
                if lead > 0 && sp.len() >= lead && sp[..lead] == base[..lead] && base[lead..].iter().all(|&c| is_digit_or_symbol(c) || c == 0x20 || c == 0x3000) {
                    push_ruby(&mut out, &base[..lead], at, kana_of(&p.pron));
                    continue;
                }
            }
        }
        // The parts' spellings cover the word in order (十 二 over 12): where either side is kana, both must be the
        // same kana, so that a part is not put over the wrong characters (百 四 十 ドル over ドル140).
        let spelled: usize = t.parts.iter().map(|p| p.spelling.chars().count()).sum();
        let lined_up = || {
            let mut k = 0;
            t.parts.iter().all(|p| {
                p.spelling.chars().all(|c| {
                    let (x, y) = (base[k], c as u32);
                    k += 1;
                    (is_kanji(x) && is_kanji(y)) || hira(x) == hira(y)
                })
            })
        };
        if t.parts.len() > 1 && spelled == len && t.parts.iter().all(|p| !p.spelling.is_empty()) && lined_up() {
            let mut k = 0;
            for p in &t.parts {
                let m = p.spelling.chars().count();
                push_ruby(&mut out, &base[k..k + m], at + k, kana_of(&p.pron));
                k += m;
            }
        } else {
            let mut kana = Vec::new();
            for p in &t.parts {
                kana.extend(kana_of(&p.pron));
            }
            push_ruby(&mut out, &base, at, kana);
        }
    }
    // Some pictures are normalized to kanji and letters (🈵 満, 🅿 P): none over them alone, either.
    let chars: Vec<u32> = text.chars().map(|c| c as u32).collect();
    out.retain(|r| !chars[r.begin..r.end].iter().all(|&c| is_picture(c)));
    out
}

#[no_mangle]
pub unsafe extern "C" fn shape(_plan: u32, font: u32, buffer: u32, features: u32, num_features: u32) -> i32 {
    let mut c = Contents { length: 0, info: core::ptr::null_mut(), pos: core::ptr::null_mut() };
    if buffer_copy_contents(buffer, &mut c) == 0 {
        return 0;
    }
    let n = c.length as usize;
    let mut text = String::with_capacity(4 * n);
    let mut clusters = Vec::with_capacity(n + 1);
    let mut cps: Vec<u32> = Vec::with_capacity(n);
    for i in 0..n {
        let info = *c.info.add(i);
        cps.push(info.codepoint);
        text.push(char::from_u32(info.codepoint).unwrap_or('\u{FFFD}'));
        clusters.push(info.cluster);
    }
    clusters.push(u32::MAX);
    buffer_contents_free(&mut c);

    let st = state(font);
    let rubies = match st {
        Some(s) if n > 0 => readings(&s.analyzer, &text, n),
        _ => Vec::new(),
    };
    if shape_with(font, buffer, features, num_features, b"ot\0".as_ptr()) == 0 {
        return 0;
    }
    let st = match st {
        Some(s) if !rubies.is_empty() => s,
        _ => return 1,
    };

    let mut c = Contents { length: 0, info: core::ptr::null_mut(), pos: core::ptr::null_mut() };
    if buffer_copy_contents(buffer, &mut c) == 0 {
        return 0;
    }
    let glyphs = core::slice::from_raw_parts(c.info, c.length as usize);
    let pos = core::slice::from_raw_parts(c.pos, c.length as usize);
    let extra: usize = rubies.iter().map(|r| r.kana.len()).sum();
    let mut oi: Vec<Info> = Vec::with_capacity(glyphs.len() + extra);
    let mut op: Vec<Pos> = Vec::with_capacity(glyphs.len() + extra);
    // The characters that carry a reading; a reading may reach over a neighbour only if it carries none.
    let mut covered = vec![false; n];
    for r in &rubies {
        for x in &mut covered[r.begin..r.end] {
            *x = true;
        }
    }
    let free = |i: usize| i < n && !covered[i] && may_overhang(cps[i]);
    // Clusters run forward (left to right): the glyphs of characters [b, e) are those with clusters in
    // [clusters[b], clusters[e]). `pen` is where the next glyph starts; `ruby_end` where the last reading ends.
    let mut g = 0;
    let mut pen: i32 = 0;
    let mut ruby_end: i32 = i32::MIN;
    for r in &rubies {
        while g < glyphs.len() && glyphs[g].cluster < clusters[r.begin] {
            oi.push(glyphs[g]);
            op.push(pos[g]);
            pen += pos[g].x_advance;
            g += 1;
        }
        let base_start = pen;
        let bf = oi.len();
        let mut w = 0;
        while g < glyphs.len() && glyphs[g].cluster < clusters[r.end] {
            oi.push(glyphs[g]);
            op.push(pos[g]);
            w += pos[g].x_advance;
            g += 1;
        }
        let bl = oi.len();
        // The reading in each width the font has: (glyph, advance) per kana.
        let levels = ruby_levels(st.ruby);
        let glyphs_at = |lv: usize| -> (Vec<(u32, i32)>, i32) {
            let mut v = Vec::with_capacity(r.kana.len());
            let mut rw = 0;
            for &k in &r.kana {
                let gid = ruby_glyph(st.ruby, k, lv);
                if gid != 0 {
                    let a = font_get_glyph_h_advance(font, gid);
                    v.push((gid, a));
                    rw += a;
                }
            }
            (v, rw)
        };
        let (mut kana, mut rw) = glyphs_at(0);
        if kana.is_empty() {
            pen = base_start + w;
            continue;
        }
        // Where the reading starts, relative to the base's start.
        let mut left = (w - rw) / 2;
        if rw > w {
            // Over a neighbour that is kana or punctuation without a reading, the reading may reach by up to one
            // of its own (full width) characters, as JIS X 4051 allows, but not over the previous reading.
            let one = rw / kana.len() as i32;
            let room_l = if r.begin > 0 && free(r.begin - 1) {
                core::cmp::max(0, core::cmp::min(one, base_start - ruby_end))
            } else {
                0
            };
            let room_r = if free(r.end) { one } else { 0 };
            // How far it reaches left and right, and what is still missing, for a reading `ex` wider than the base.
            let fit = |ex: i32| -> (i32, i32, i32) {
                let half = ex / 2;
                let mut l = core::cmp::min(half, room_l);
                let mut rr = core::cmp::min(ex - half, room_r);
                rr = core::cmp::min(room_r, rr + (half - l));
                l = core::cmp::min(room_l, l + (ex - l - rr));
                (l, rr, ex - l - rr)
            };
            // If it does not fit, the reading is condensed: the widest of the narrower widths that fits, or the
            // narrowest; what is still missing is made by spacing the base out, 1:2:1 (half a share before the
            // first character and after the last).
            let (mut l, _, mut need) = fit(rw - w);
            let mut lv = 1;
            while need > 0 && lv < levels {
                let (k2, rw2) = glyphs_at(lv);
                if k2.len() == kana.len() {
                    kana = k2;
                    rw = rw2;
                }
                let f2 = fit(core::cmp::max(0, rw - w));
                l = f2.0;
                need = f2.2;
                lv += 1;
            }
            if rw <= w {
                l = -(w - rw) / 2;
                need = 0;
            }
            if need > 0 {
                let shares = op[bf..bl].iter().filter(|p| p.x_advance != 0).count() as i32;
                if shares > 0 {
                    let unit = need / shares;
                    let mut extra = need - unit * shares;
                    for p in &mut op[bf..bl] {
                        if p.x_advance != 0 {
                            let u = unit + if extra > 0 { 1 } else { 0 };
                            extra -= if extra > 0 { 1 } else { 0 };
                            p.x_offset += u / 2;
                            p.x_advance += u;
                            w += u;
                        }
                    }
                }
            }
            left = -l;
        }
        // The kana: glyphs with no advance, placed from `left` (they follow the base, so the pen is at its end).
        let mut x = left - w;
        for (gid, a) in kana {
            oi.push(Info { codepoint: gid, mask: 0, cluster: clusters[r.begin], var1: 0, var2: 0 });
            op.push(Pos { x_advance: 0, y_advance: 0, x_offset: x, y_offset: 0, var: 0 });
            x += a;
        }
        pen = base_start + w;
        ruby_end = core::cmp::max(ruby_end, base_start + left + rw);
    }
    while g < glyphs.len() {
        oi.push(glyphs[g]);
        op.push(pos[g]);
        g += 1;
    }
    buffer_contents_free(&mut c);
    let o = Contents { length: oi.len() as u32, info: oi.as_mut_ptr(), pos: op.as_mut_ptr() };
    buffer_set_contents(buffer, &o)
}
