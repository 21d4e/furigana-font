//! Counter suffixes: Mecari's counter_suffix/suffix_word_verbalizer.cc and suffix_word_verbalizer_rules.cc. Reads the
//! model's SuffixWordVerbalizerData flatbuffer as it is: given a number's last reading word and a counter's reading,
//! it tells how the two change (いち+ほん → いっ+ぽん).

use crate::model::{fb_field, fb_root, fb_table, fb_u32, fb_u8, fb_vec, rd_u32};
use crate::unicode::{SC_HAN, SC_KATAKANA, SC_LATIN};
use alloc::string::String;

pub struct Verbalizer<'a> {
    b: &'a [u8],
    word_map: (usize, usize),
    exc_map: Option<(usize, usize)>,
    exc_vals: (usize, usize),
    unidic_map: (usize, usize),
    unidic_vals: (usize, usize),
    general: Option<(usize, usize)>,
}

/// NumberSuffixEuphony
#[derive(Default)]
struct Euphony<'a> {
    to_replace: usize, // bytes of the number's last word to replace
    replacement: &'a str,
    change: u8, // 0 none, 1 voice, 2 devoice, 3 replace
    suf_replacement: &'a str,
    preserve: bool,
}
impl<'a> Euphony<'a> {
    fn found(&self) -> bool {
        !self.replacement.is_empty() || self.change != 0 || self.preserve
    }
}

fn elem(b: &[u8], v: (usize, usize), i: usize) -> usize {
    let p = v.0 + 4 * i;
    p + rd_u32(b, p) as usize
}
fn fstr(b: &[u8], t: usize, i: usize) -> Option<&str> {
    fb_field(b, t, i).map(|p| {
        let s = p + rd_u32(b, p) as usize;
        let n = rd_u32(b, s) as usize;
        core::str::from_utf8(&b[s + 4..s + 4 + n]).unwrap_or("")
    })
}
fn vstr(b: &[u8], v: (usize, usize), i: usize) -> &str {
    let s = v.0 + 4 * i;
    let s = s + rd_u32(b, s) as usize;
    let n = rd_u32(b, s) as usize;
    core::str::from_utf8(&b[s + 4..s + 4 + n]).unwrap_or("")
}
/// LookupByKey: binary search over a vector of tables sorted by a string key (field `k`).
fn lookup(b: &[u8], v: (usize, usize), k: usize, key: &str) -> Option<usize> {
    let (mut lo, mut hi) = (0usize, v.1);
    while lo < hi {
        let mid = (lo + hi) / 2;
        let t = elem(b, v, mid);
        match fstr(b, t, k).unwrap_or("").as_bytes().cmp(key.as_bytes()) {
            core::cmp::Ordering::Less => lo = mid + 1,
            core::cmp::Ordering::Greater => hi = mid,
            core::cmp::Ordering::Equal => return Some(t),
        }
    }
    None
}

pub fn has_katakana_script(c: u32, script: u8) -> bool {
    script == SC_KATAKANA
        || matches!(c, 0x3001..=0x3003 | 0x3008..=0x3011 | 0x3013..=0x301F | 0x3030..=0x3035 | 0x3037 | 0x303C..=0x303D
            | 0x3099..=0x309C | 0x30A0 | 0x30FB | 0x30FC | 0xFF61..=0xFF65 | 0xFF70 | 0xFF9E..=0xFF9F)
}

impl<'a> Verbalizer<'a> {
    pub fn new(b: &'a [u8]) -> Option<Self> {
        let r = fb_root(b, 0);
        let wm = fb_table(b, r, 0)?;
        let rules = fb_table(b, r, 1)?;
        Some(Verbalizer {
            b,
            word_map: fb_vec(b, wm, 0)?,
            exc_map: fb_vec(b, rules, 0),
            exc_vals: fb_vec(b, rules, 1).unwrap_or((0, 0)),
            unidic_map: fb_vec(b, rules, 2).unwrap_or((0, 0)),
            unidic_vals: fb_vec(b, rules, 3).unwrap_or((0, 0)),
            general: fb_vec(b, rules, 4),
        })
    }

    /// The SuffixWordMapWord for a suffix and its reading.
    fn word(&self, suffix: &str, reading: &str) -> Option<usize> {
        let lower: String = suffix.chars().map(|c| c.to_ascii_lowercase()).collect();
        let e = lookup(self.b, self.word_map, 0, &lower)?;
        let words = fb_vec(self.b, e, 1)?;
        lookup(self.b, words, 0, reading)
    }

    pub fn is_counter_suffix(&self, suffix: &str, reading: &str) -> bool {
        self.word(suffix, reading).is_some()
    }

    /// Verbalize: Some((number's last word, counter reading)) if either changes.
    #[allow(clippy::too_many_arguments)]
    pub fn verbalize(
        &self,
        number: &str,
        suffix: &str,
        num_last: &str,
        suf_reading: &str,
        frac_digits: usize,
        cp_before: &str,
        script_of: &dyn Fn(u32) -> u8,
    ) -> Option<(String, String)> {
        let b = self.b;
        let mut norm: &str = suf_reading;
        let set = |m: &Euphony, norm: &str| -> Option<(String, String)> {
            let mut num = String::from(num_last);
            if !m.replacement.is_empty() {
                num.truncate(num_last.len() - m.to_replace);
                num.push_str(m.replacement);
            }
            let suf = rewrite(norm, m.change, m.suf_replacement);
            if num != num_last || suf != suf_reading {
                Some((num, suf))
            } else {
                None
            }
        };
        if let Some(em) = self.exc_map {
            let mut it = lookup(b, em, 0, suffix);
            if it.is_none() {
                let mut k = String::from(suffix);
                k.push('\t');
                k.push_str(suf_reading);
                it = lookup(b, em, 0, &k);
            }
            if let Some(it) = it {
                let idx = fb_u32(b, it, 1, 0) as usize;
                let rule = elem(b, self.exc_vals, idx);
                let m = self.exception_rule(rule, number, num_last, cp_before);
                if m.found() {
                    return set(&m, norm);
                }
            }
        }
        if let Some(w) = self.word(suffix, suf_reading) {
            if let Some(c) = fstr(b, w, 2) {
                norm = c;
            }
            if let Some(cat) = fstr(b, w, 1) {
                if let Some(rm) = lookup(b, self.unidic_map, 0, cat) {
                    let idx = fb_u32(b, rm, 1, 0) as usize;
                    let rule = elem(b, self.unidic_vals, idx);
                    if let Some(np) = fb_vec(b, rule, 0) {
                        let m = self.apply_rule(np, frac_digits, num_last);
                        if m.found() {
                            return set(&m, norm);
                        }
                    }
                    return if norm != suf_reading { Some((String::from(num_last), String::from(norm))) } else { None };
                }
            }
        }
        if let Some(g) = self.general {
            let cat = general_category(suffix, norm, script_of);
            // LookupByKey on a ubyte key
            let (mut lo, mut hi) = (0usize, g.1);
            let mut found = None;
            while lo < hi {
                let mid = (lo + hi) / 2;
                let t = elem(b, g, mid);
                let k = fb_u8(b, t, 0, 0);
                if k < cat {
                    lo = mid + 1;
                } else if k > cat {
                    hi = mid;
                } else {
                    found = Some(t);
                    break;
                }
            }
            if let Some(t) = found {
                if let Some(np) = fb_vec(b, t, 1) {
                    let m = self.apply_rule(np, frac_digits, num_last);
                    if m.found() {
                        return set(&m, norm);
                    }
                }
            }
        }
        if norm != suf_reading {
            Some((String::from(num_last), String::from(norm)))
        } else {
            None
        }
    }

    fn apply_rule(&self, matchers: (usize, usize), frac_digits: usize, r: &str) -> Euphony<'a> {
        let b: &'a [u8] = self.b;
        let apply = |m: usize, to_replace: &str, sokuon: &'static str| -> Euphony<'a> {
            let mut res = Euphony::default();
            let lt = fb_u8(b, m, 5, 0) as usize;
            if lt != 0 && frac_digits >= lt {
                return res;
            }
            let suf = fb_u8(b, m, 3, 0);
            if suf == 1 {
                res.change = 1;
            } else if suf == 2 {
                res.change = 2;
            } else if let Some(s) = fstr(b, m, 4) {
                res.change = 3;
                res.suf_replacement = s;
            }
            if let Some(rep) = fstr(b, m, 2) {
                res.to_replace = to_replace.len();
                res.replacement = rep;
            } else if fb_u8(b, m, 1, 0) != 0 {
                if sokuon.is_empty() {
                    return res;
                }
                res.to_replace = to_replace.len();
                res.replacement = sokuon;
            }
            res
        };
        for i in 0..matchers.1 {
            let m = elem(b, matchers, i);
            match fb_u8(b, m, 0, 0) {
                1 if r.ends_with("いち") => return apply(m, "いち", "いっ"),
                3 if r.ends_with("さん") => return apply(m, "さん", ""),
                4 if r.ends_with("よん") => return apply(m, "よん", "よっ"),
                6 if r.ends_with("ろく") => return apply(m, "ろく", "ろっ"),
                7 if r.ends_with("なな") => return apply(m, "なな", ""),
                8 if r.ends_with("はち") => return apply(m, "はち", "はっ"),
                9 => {
                    if r.len() >= 9 && r.get(..r.len() - 3).map_or(false, |x| x.ends_with("きゅ")) {
                        if r.ends_with('ー') {
                            return apply(m, "きゅー", "");
                        }
                        if r.ends_with('う') {
                            return apply(m, "きゅう", "");
                        }
                    }
                }
                10 => {
                    if r.len() >= 9 && r.get(..r.len() - 3).map_or(false, |x| x.ends_with("じゅ")) {
                        if r.ends_with('ー') {
                            return apply(m, "じゅー", "じゅっ");
                        }
                        if r.ends_with('う') {
                            return apply(m, "じゅう", "じゅっ");
                        }
                    }
                }
                100 => {
                    if r.len() >= 9 && r.ends_with("ゃく") {
                        match r.get(r.len() - 9..r.len() - 6).unwrap_or("") {
                            "ひ" => return apply(m, "ひゃく", "ひゃっ"),
                            "び" => return apply(m, "びゃく", "びゃっ"),
                            "ぴ" => return apply(m, "ぴゃく", "ぴゃっ"),
                            _ => {}
                        }
                    }
                }
                101 if r.ends_with("せん") => return apply(m, "せん", ""),
                101 if r.ends_with("ぜん") => return apply(m, "ぜん", ""),
                102 if r.ends_with("まん") => return apply(m, "まん", ""),
                90 if r.ends_with("ぜろ") => return apply(m, "ぜろ", ""),
                91 if r.ends_with("なに") => return apply(m, "なに", ""),
                92 if r.ends_with("なん") => return apply(m, "なん", ""),
                1 | 3 | 4 | 6 | 7 | 8 | 101 | 102 | 90 | 91 | 92 => {}
                _ => return Euphony::default(),
            }
        }
        Euphony::default()
    }

    fn exception_rule(&self, rule: usize, number: &str, num_last: &str, cp_before: &str) -> Euphony<'a> {
        let b: &'a [u8] = self.b;
        let mut res = Euphony::default();
        let apply = |p: usize, mut res: Euphony<'a>| -> Euphony<'a> {
            if fb_u8(b, p, 2, 0) != 0 {
                res.preserve = true;
            } else {
                if let Some(n) = fstr(b, p, 0) {
                    res.to_replace = num_last.len();
                    res.replacement = n;
                }
                if let Some(s) = fstr(b, p, 1) {
                    res.change = 3;
                    res.suf_replacement = s;
                }
            }
            res
        };
        if let Some(ne) = fb_vec(b, rule, 0) {
            if !cp_before.is_empty() {
                for i in 0..ne.1 {
                    if vstr(b, ne, i) == cp_before {
                        return res;
                    }
                }
            }
        }
        if let Some(nm) = fb_vec(b, rule, 1) {
            let num: i32 = match number {
                "10" | "十" => 10,
                "14" | "十四" => 14,
                "17" | "十七" => 17,
                "24" | "二十四" => 24,
                "27" | "二十七" => 27,
                _ => {
                    let mut s = number;
                    if s.len() > 1 && s.as_bytes()[0] == b'0' {
                        s = &s[1..];
                    }
                    let mut it = s.chars();
                    match (it.next(), it.next()) {
                        (Some(c), None) => crate::semiotic::digit_ak(c as u32),
                        _ => -1,
                    }
                }
            };
            if num != -1 {
                for i in 0..nm.1 {
                    let m = elem(b, nm, i);
                    let cpb = fstr(b, m, 0);
                    if cpb.is_none() || cpb == Some(cp_before) {
                        if let Some(eq) = fb_vec(b, m, 1) {
                            for j in 0..eq.1 {
                                if b[eq.0 + j] as i32 == num {
                                    if let Some(p) = fb_table(b, m, 2) {
                                        return apply(p, res);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        if let Some(ld) = fb_vec(b, rule, 2) {
            let last = number.chars().last().map(|c| crate::semiotic::digit_ak(c as u32)).unwrap_or(-1);
            if last != -1 {
                for i in 0..ld.1 {
                    let m = elem(b, ld, i);
                    if let Some(eq) = fb_vec(b, m, 0) {
                        for j in 0..eq.1 {
                            if b[eq.0 + j] as i32 == last {
                                if let Some(p) = fb_table(b, m, 1) {
                                    return apply(p, res);
                                }
                            }
                        }
                    }
                }
            }
        }
        if let Some(nt) = fb_vec(b, rule, 3) {
            for i in 0..nt.1 {
                let m = elem(b, nt, i);
                if let Some(eq) = fb_vec(b, m, 0) {
                    for j in 0..eq.1 {
                        if vstr(b, eq, j) == number {
                            if let Some(p) = fb_table(b, m, 1) {
                                return apply(p, res);
                            }
                        }
                    }
                }
            }
        }
        if let Some(o) = fb_table(b, rule, 4) {
            if let Some(p) = fb_table(b, o, 0) {
                return apply(p, res);
            }
        }
        res.preserve = false;
        res
    }
}

fn to_voiced(w: u32) -> u32 {
    if ((0x304B..=0x3061).contains(&w) && w % 2 == 1) || ((0x3064..=0x3068).contains(&w) && w % 2 == 0) || ((0x306F..=0x307B).contains(&w) && w % 3 == 0) {
        w + 1
    } else if w == 0x308F {
        0x3070
    } else {
        w
    }
}
fn to_unvoiced(w: u32) -> u32 {
    if (0x306F..=0x307B).contains(&w) && w % 3 == 0 {
        w + 2
    } else if w == 0x308F {
        0x3071
    } else {
        w
    }
}
fn rewrite(reading: &str, change: u8, replacement: &str) -> String {
    match change {
        3 => String::from(replacement),
        1 | 2 => {
            let mut it = reading.chars();
            let Some(w) = it.next() else { return String::new() };
            let w = if change == 1 { to_voiced(w as u32) } else { to_unvoiced(w as u32) };
            let mut s = String::new();
            s.push(char::from_u32(w).unwrap_or('\u{FFFD}'));
            s.push_str(it.as_str());
            s
        }
        _ => String::from(reading),
    }
}

/// GetGeneralCounterCategory, on the UTF-8 bytes of the reading as Mecari does.
fn general_category(s: &str, r: &str, script_of: &dyn Fn(u32) -> u8) -> u8 {
    if (s == "F" || s == "階") && r == "かい" {
        return 12;
    }
    if (s.starts_with("キロ") || s.starts_with('k') || s.starts_with('K')) && r.starts_with("きろ") {
        return 11;
    }
    let rb = r.as_bytes();
    if rb.len() < 3 || rb[0] != 0xE3 {
        return 0;
    }
    let x81 = rb[1] == 0x81;
    if !x81 && rb[1] != 0x82 {
        return 0;
    }
    let u2 = rb[2];
    let r1: &[u8] = if rb.len() <= 3 { &[] } else { &rb[3..core::cmp::min(6, rb.len())] };
    if (x81
        && ((0x82..=0xA2).contains(&u2) && u2 % 2 == 0 && u2 != 0x98
            || (0xB0..=0xBC).contains(&u2) && u2 % 3 == 2
            || matches!(u2, 0xA5 | 0xA7 | 0xA9 | 0xBE | 0xBF)))
        || (!x81 && (matches!(u2, 0x80..=0x82) || (0x89..=0x8D).contains(&u2)))
    {
        return 1;
    }
    if u2 == 0x98 {
        if r1 == "ゃ".as_bytes() || r1 == "ゅ".as_bytes() || r1 == "ょ".as_bytes() {
            return 2;
        }
        return 4;
    }
    if x81 && (0xAA..=0xAE).contains(&u2) {
        if (s.starts_with("ナノ") || s.starts_with('n')) && r.starts_with("なの") {
            return 0;
        }
        return 3;
    }
    let kakikukeko = x81 && (0x8B..=0x93).contains(&u2) && u2 % 2 == 1;
    let cps: alloc::vec::Vec<u32> = s.chars().map(|c| c as u32).collect();
    let starts = !cps.is_empty() && {
        let c0 = cps[0];
        let sc0 = script_of(c0);
        sc0 == SC_LATIN
            || c0 == '%' as u32
            || (has_katakana_script(c0, sc0) && (cps.len() == 1 || has_katakana_script(cps[1], script_of(cps[1]))))
    };
    if starts {
        if kakikukeko {
            return 5;
        }
        if x81 && (0xB0..=0xBD).contains(&u2) && u2 % 3 != 1 {
            return 6;
        }
    }
    if kakikukeko {
        return 7;
    }
    if x81 && ((0x95..=0xA1).contains(&u2) && u2 % 2 == 1 || matches!(u2, 0xA4 | 0xA6 | 0xA8)) {
        return 8;
    }
    if x81 && (0xAF..=0xBB).contains(&u2) && u2 % 3 == 1 && r1 != "ー".as_bytes() && cps.iter().any(|&c| script_of(c) == SC_HAN) {
        return 9;
    }
    if s == "羽" && r == "わ" {
        return 10;
    }
    0
}
