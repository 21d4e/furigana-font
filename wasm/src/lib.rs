//! mecari-rs in HarfBuzz's Wasm shaper: shapes the text with the font's OpenType tables, then puts the readings
//! mecari-rs finds above the kanji and letters, as ruby glyphs.
//!
//! The font holds: 'Wasm' (this module), 'Mrs ' (the model, analyzer/tools/convert.py's output) and 'Rby ' (a map from
//! kana to the font's ruby glyphs in many widths, and the numbers that say where ruby may go; make_font.py describes it).
//! Ruby looks as in the GSUB font, but its place is worked out here, from the free space in the line: ruby/README.md.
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
    fn font_get_scale(font: u32, x: *mut i32, y: *mut i32);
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
/// The numbers in 'Rby ' are in 1/UNIT.
const UNIT: i64 = 10000;
/// How far ruby may reach (ruby/README.md): the numbers of ruby/ruby_style.py, as make_font.py put them into 'Rby '.
struct Rules {
    reach: i32,      // over characters without ruby
    gap: i32,        // left free between two long rubies, if there is room
    lean: i32,       // over a kanji or a letter
    edge_left: i32,  // past the ends of the line
    edge_right: i32,
    spread: i64,     // kana over several characters may move apart up to this many times their width
    squeeze: i64,    // a reading that is too wide first becomes this narrow, and only then reaches further
}
fn rules(map: &[u8], em: i32) -> Rules {
    let part = |i: usize| (rd32(map, 8 + 4 * i) as i64 * em as i64 / UNIT) as i32;
    Rules { reach: part(0), gap: part(1), lean: part(2), edge_left: part(3), edge_right: part(4), spread: rd32(map, 28) as i64, squeeze: rd32(map, 32) as i64 }
}
const WIDTHS: usize = 36;
/// The number of ruby widths in 'Rby '.
fn ruby_levels(map: &[u8]) -> usize {
    rd32(map, 4) as usize
}
/// The widest width that is at most `room` / `full` of the full one, or the narrowest.
fn ruby_level(map: &[u8], room: i32, full: i32) -> usize {
    let n = ruby_levels(map);
    (0..n).find(|&i| rd32(map, WIDTHS + 4 * i) as i64 * full as i64 <= room as i64 * UNIT).unwrap_or(n - 1)
}
/// The ruby glyph for a kana in width `level` (0: full), or 0.
fn ruby_glyph(map: &[u8], cp: u32, level: usize) -> u32 {
    let (n, m) = (rd32(map, 0) as usize, ruby_levels(map));
    let base = WIDTHS + 4 * m;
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

/// All but kana and white space: kanji, Latin letters, and also digits and symbols, which takes_ruby() leaves out.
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

/// A reading over its characters: where they start and end in the line, and how wide the reading wants to be.
struct Place {
    begin: i32,
    end: i32,
    kana: i32,
    one: bool,         // over a single character
    kanji: [bool; 2],  // the characters before and after are kanji or letters
}
impl Place {
    /// What the reading is too wide by.
    fn excess(&self) -> i32 {
        core::cmp::max(self.kana - (self.end - self.begin), 0)
    }
    /// What it leaves free over its character on each side. Over several characters it is spread out: nothing.
    fn free(&self) -> i32 {
        if self.one { core::cmp::max((self.end - self.begin - self.kana) / 2, 0) } else { 0 }
    }
}
/// How wide a reading wants to be over characters `over` wide, if it is `full` at full size: one that is too wide becomes
/// a little narrower, so that it reaches less far.
fn wanted(full: i32, over: i32, rule: &Rules) -> i32 {
    let squeezed = (full as i64 * rule.squeeze + UNIT - 1) / UNIT;
    core::cmp::min(full, core::cmp::max(over, squeezed as i32))
}
/// How far each reading reaches to the left and to the right of its characters. A reading that is too wide takes what
/// it needs from the free space beside it, half on each side; what one side cannot give, the other does. Two that want
/// the same space share it.
fn reaches(p: &[Place], line: i32, rule: &Rules) -> Vec<[i32; 2]> {
    use core::cmp::{max, min};
    let n = p.len();
    // The space between a reading and the next that both together may take, if both are too wide.
    let shared = |i: usize| {
        let space = p[i + 1].begin - p[i].end;
        max(space - rule.gap, min(space, rule.reach))
    };
    let most: Vec<[i32; 2]> = (0..n)
        .map(|i| {
            let side = |space: i32, next: Option<usize>, edge: i32, kanji: bool| {
                min(if kanji { rule.lean } else { rule.reach }, space + next.map_or(edge, |j| p[j].free()))
            };
            let (prev, next) = (i.checked_sub(1), if i + 1 < n { Some(i + 1) } else { None });
            [
                side(p[i].begin - prev.map_or(0, |j| p[j].end), prev, rule.edge_left, p[i].kanji[0]),
                side(next.map_or(line, |j| p[j].begin) - p[i].end, next, rule.edge_right, p[i].kanji[1]),
            ]
        })
        .collect();
    let mut out: Vec<[i32; 2]> = (0..n).map(|i| most[i].map(|m| max(min(m, p[i].excess() / 2), 0))).collect();
    for i in 1..n {
        let (a, b) = (out[i - 1][1], out[i][0]);
        if a > 0 && b > 0 && a + b > shared(i - 1) {
            let all = shared(i - 1);
            out[i - 1][1] = min(a, max(all / 2, all - b));
            out[i][0] = min(b, all - out[i - 1][1]);
        }
    }
    for i in 0..n {
        for side in [1, 0] {
            let missing = p[i].excess() - out[i][0] - out[i][1];
            let other = match side {
                0 if i > 0 && out[i - 1][1] > 0 => shared(i - 1) - out[i - 1][1],
                1 if i + 1 < n && out[i + 1][0] > 0 => shared(i) - out[i + 1][0],
                _ => i32::MAX,
            };
            out[i][side] = max(out[i][side], min(min(most[i][side], other), out[i][side] + missing));
        }
    }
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
    let (mut em, mut em_y) = (0, 0);
    font_get_scale(font, &mut em, &mut em_y);
    let rule = rules(st.ruby, em);
    // Where each character starts in the line; those of one cluster start together.
    let mut start = vec![0i32; n + 1];
    let mut i = 0;
    for (g, p) in glyphs.iter().zip(pos) {
        while i + 1 < n && clusters[i + 1] <= g.cluster {
            i += 1;
        }
        start[i + 1] += p.x_advance;
    }
    for i in 0..n {
        start[i + 1] += start[i];
    }
    // A reading's kana in one of the widths the font has: (glyph, advance), and their sum.
    let glyphs_at = |r: &Ruby, lv: usize| -> (Vec<(u32, i32)>, i32) {
        let v: Vec<(u32, i32)> = (r.kana.iter())
            .map(|&k| ruby_glyph(st.ruby, k, lv))
            .filter(|&gid| gid != 0)
            .map(|gid| (gid, font_get_glyph_h_advance(font, gid)))
            .collect();
        let sum = v.iter().map(|x| x.1).sum();
        (v, sum)
    };
    let places: Vec<Place> = (rubies.iter())
        .map(|r| Place {
            begin: start[r.begin],
            end: start[r.end],
            kana: wanted(glyphs_at(r, 0).1, start[r.end] - start[r.begin], &rule),
            one: r.end - r.begin == 1,
            kanji: [r.begin > 0 && takes_ruby(cps[r.begin - 1]), r.end < n && takes_ruby(cps[r.end])],
        })
        .collect();
    let reach = reaches(&places, start[n], &rule);
    // Clusters run forward (left to right): the glyphs of characters [b, e) are those with clusters in
    // [clusters[b], clusters[e]).
    let mut g = 0;
    for (r, [left, right]) in rubies.iter().zip(reach) {
        while g < glyphs.len() && glyphs[g].cluster < clusters[r.begin] {
            oi.push(glyphs[g]);
            op.push(pos[g]);
            g += 1;
        }
        let mut w = 0;
        while g < glyphs.len() && glyphs[g].cluster < clusters[r.end] {
            oi.push(glyphs[g]);
            op.push(pos[g]);
            w += pos[g].x_advance;
            g += 1;
        }
        let (mut kana, mut rw) = glyphs_at(r, 0);
        if kana.is_empty() {
            continue;
        }
        // Where the first kana starts, from the start of the characters, and the space between two kana. The text
        // keeps its width: a long reading reaches over its neighbours, and is made narrower if that is not enough.
        let (x0, gap);
        if rw > w {
            (kana, rw) = glyphs_at(r, ruby_level(st.ruby, left + w + right, rw));
            x0 = core::cmp::max(-left, core::cmp::min((w - rw) / 2, w + right - rw));
            gap = 0;
        } else {
            let k = kana.len() as i32;
            let most = (rw as i64 * (rule.spread - UNIT) / UNIT) as i32 / k;
            gap = if k > 1 && r.end - r.begin > 1 { core::cmp::min((w - rw) / k, most) } else { 0 };
            x0 = (w - rw - gap * (k - 1)) / 2;
        }
        // The kana: glyphs with no advance (they follow the characters, so the pen is at their end).
        let mut x = x0 - w;
        for (gid, a) in kana {
            oi.push(Info { codepoint: gid, mask: 0, cluster: clusters[r.begin], var1: 0, var2: 0 });
            op.push(Pos { x_advance: 0, y_advance: 0, x_offset: x, y_offset: 0, var: 0 });
            x += a + gap;
        }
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
