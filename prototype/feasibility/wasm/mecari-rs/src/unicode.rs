//! Unicode properties from the converted file (ICU's general category and script, a few flags), Mecari's
//! character categories built from them, and Mecari's input normalization.

use crate::model::{rd_u16, rd_u32};
use alloc::string::String;
use alloc::vec::Vec;

// ICU's UCharCategory values.
pub const GC_LU: u8 = 1;
pub const GC_LL: u8 = 2;
pub const GC_LT: u8 = 3;
pub const GC_LM: u8 = 4;
pub const GC_LO: u8 = 5;
pub const GC_MN: u8 = 6;
pub const GC_ME: u8 = 7;
pub const GC_MC: u8 = 8;
pub const GC_ND: u8 = 9;
pub const GC_NL: u8 = 10;
pub const GC_NO: u8 = 11;
pub const GC_ZS: u8 = 12;
pub const GC_ZL: u8 = 13;
pub const GC_ZP: u8 = 14;
pub const GC_CC: u8 = 15;
pub const GC_CF: u8 = 16;
pub const GC_PD: u8 = 19;
pub const GC_PS: u8 = 20;
pub const GC_PE: u8 = 21;
pub const GC_PC: u8 = 22;
pub const GC_PO: u8 = 23;
pub const GC_SM: u8 = 24;
pub const GC_SC: u8 = 25;
pub const GC_SK: u8 = 26;
pub const GC_SO: u8 = 27;
pub const GC_PI: u8 = 28;
pub const GC_PF: u8 = 29;

// ICU's UScriptCode values.
pub const SC_COMMON: u8 = 0;
pub const SC_INHERITED: u8 = 1;
pub const SC_CYRILLIC: u8 = 8;
pub const SC_GREEK: u8 = 14;
pub const SC_HAN: u8 = 17;
pub const SC_HANGUL: u8 = 18;
pub const SC_HIRAGANA: u8 = 20;
pub const SC_KATAKANA: u8 = 22;
pub const SC_KHMER: u8 = 23;
pub const SC_LAO: u8 = 24;
pub const SC_LATIN: u8 = 25;
pub const SC_MYANMAR: u8 = 28;
pub const SC_THAI: u8 = 38;
pub const SC_KATAKANA_OR_HIRAGANA: u8 = 54;
pub const SC_JAPANESE: u8 = 105;

pub const F_WHITESPACE: u8 = 1;
pub const F_KATAKANA_BLOCK: u8 = 2;
pub const F_HAS_LATIN: u8 = 4;

// Mecari's CharacterCategory (char_category_enum.h).
pub const CAT_LATIN_L: u8 = 0;
pub const CAT_LATIN_N: u8 = 1;
pub const CAT_HAN_L: u8 = 2;
pub const CAT_HAN_N: u8 = 3;
pub const CAT_HANGUL_L: u8 = 4;
pub const CAT_HIRAGANA_L: u8 = 5;
pub const CAT_KATAKANA_L: u8 = 6;
pub const CAT_CYRILLIC_L: u8 = 7;
pub const CAT_GREEK_L: u8 = 8;
pub const CAT_GREEK_N: u8 = 9;
pub const CAT_CC: u8 = 10;
pub const CAT_CF: u8 = 11;
pub const CAT_L: u8 = 12;
pub const CAT_LM: u8 = 13;
pub const CAT_LO: u8 = 14;
pub const CAT_MC: u8 = 15;
pub const CAT_ME: u8 = 16;
pub const CAT_MN: u8 = 17;
pub const CAT_ND: u8 = 18;
pub const CAT_NL: u8 = 19;
pub const CAT_NO: u8 = 20;
pub const CAT_PC: u8 = 21;
pub const CAT_PD: u8 = 22;
pub const CAT_PE: u8 = 23;
pub const CAT_PF: u8 = 24;
pub const CAT_PI: u8 = 25;
pub const CAT_PO: u8 = 26;
pub const CAT_PS: u8 = 27;
pub const CAT_SC: u8 = 28;
pub const CAT_SK: u8 = 29;
pub const CAT_SM: u8 = 30;
pub const CAT_SO: u8 = 31;
pub const CAT_ZL: u8 = 32;
pub const CAT_ZP: u8 = 33;
pub const CAT_WHITE_SPACE: u8 = 34;
pub const CAT_OTHER: u8 = 35;

#[derive(Clone, Copy)]
pub struct Props {
    pub gc: u8,
    pub script: u8,
    pub flags: u8,
}

pub struct Unicode<'a> {
    runs: &'a [u8],
    norm: &'a [u8],
    comp: &'a [u8],
}

pub fn is_letter_cat(c: u8) -> bool {
    matches!(c, CAT_LATIN_L | CAT_HAN_L | CAT_HANGUL_L | CAT_HIRAGANA_L | CAT_KATAKANA_L | CAT_CYRILLIC_L | CAT_GREEK_L | CAT_L)
}
pub fn is_punct_cat(c: u8) -> bool {
    matches!(c, CAT_PC | CAT_PD | CAT_PE | CAT_PF | CAT_PI | CAT_PO | CAT_PS)
}
pub fn is_symbol_cat(c: u8) -> bool {
    matches!(c, CAT_SC | CAT_SK | CAT_SM | CAT_SO)
}
pub fn is_letter_gc(g: u8) -> bool {
    (GC_LU..=GC_LO).contains(&g)
}

impl<'a> Unicode<'a> {
    pub fn new(runs: &'a [u8], norm: &'a [u8], comp: &'a [u8]) -> Self {
        Unicode { runs, norm, comp }
    }

    pub fn props(&self, c: u32) -> Props {
        let n = self.runs.len() / 8;
        let (mut lo, mut hi) = (0, n);
        while hi - lo > 1 {
            let mid = (lo + hi) / 2;
            if rd_u32(self.runs, mid * 8) <= c {
                lo = mid;
            } else {
                hi = mid;
            }
        }
        let o = lo * 8;
        Props { gc: self.runs[o + 4], script: self.runs[o + 5], flags: self.runs[o + 6] }
    }

    /// Mecari's ComputeCharacterCategoryWithIcu (char_category_internal.cc).
    pub fn category(&self, c: u32) -> u8 {
        let p = self.props(c);
        if p.flags & F_WHITESPACE != 0 {
            return CAT_WHITE_SPACE;
        }
        let letter = matches!(p.gc, GC_LU | GC_LL | GC_LT | GC_LM | GC_LO);
        let number = matches!(p.gc, GC_ND | GC_NL | GC_NO);
        if letter || number {
            match p.script {
                SC_LATIN => return if letter { CAT_LATIN_L } else { CAT_LATIN_N },
                SC_HAN => return if letter { CAT_HAN_L } else { CAT_HAN_N },
                SC_HIRAGANA if letter => return CAT_HIRAGANA_L,
                SC_KATAKANA if letter => return CAT_KATAKANA_L,
                SC_HANGUL if letter => return CAT_HANGUL_L,
                SC_GREEK => return if letter { CAT_GREEK_L } else { CAT_GREEK_N },
                SC_CYRILLIC if letter => return CAT_CYRILLIC_L,
                _ => {}
            }
        }
        match p.gc {
            GC_LU | GC_LL | GC_LT => CAT_L,
            GC_LM => CAT_LM,
            GC_LO => CAT_LO,
            GC_MN => CAT_MN,
            GC_MC => CAT_MC,
            GC_ME => CAT_ME,
            GC_ND => CAT_ND,
            GC_NL => CAT_NL,
            GC_NO => CAT_NO,
            GC_PC => CAT_PC,
            GC_PD => CAT_PD,
            GC_PS => CAT_PS,
            GC_PE => CAT_PE,
            GC_PI => CAT_PI,
            GC_PF => CAT_PF,
            GC_PO => CAT_PO,
            GC_CC => CAT_CC,
            GC_CF => CAT_CF,
            GC_SC => CAT_SC,
            GC_SK => CAT_SK,
            GC_SM => CAT_SM,
            GC_SO => CAT_SO,
            GC_ZL => CAT_ZL,
            GC_ZP => CAT_ZP,
            GC_ZS => CAT_WHITE_SPACE,
            _ => CAT_OTHER,
        }
    }

    pub fn is_whitespace(&self, c: u32) -> bool {
        self.props(c).flags & F_WHITESPACE != 0
    }

    fn norm_lookup(&self, c: u32) -> Option<&'a [u8]> {
        let n = rd_u32(self.norm, 0) as usize;
        let idx = 4;
        let data = idx + 8 * n;
        let (mut lo, mut hi) = (0, n);
        while lo < hi {
            let mid = (lo + hi) / 2;
            let k = rd_u32(self.norm, idx + 8 * mid);
            if k == c {
                let off = rd_u16(self.norm, idx + 8 * mid + 4) as usize;
                let len = rd_u16(self.norm, idx + 8 * mid + 6) as usize;
                return Some(&self.norm[data + off..data + off + len]);
            }
            if k < c {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        None
    }

    fn compose(&self, base: u32, mark: u32) -> Option<u32> {
        for e in self.comp.chunks_exact(12) {
            if rd_u32(e, 0) == base && rd_u32(e, 4) == mark {
                return Some(rd_u32(e, 8));
            }
        }
        None
    }

    /// Mecari's NormalizeAndRewrite (input_normalization.cc), per code point: NFKC for the compatibility blocks,
    /// NFC otherwise (only kana with a following voiced mark compose across code points here), the replacements,
    /// leading and trailing white space removed, and the two rewrites (ー between digits, = between katakana).
    pub fn normalize(&self, text: &str) -> Vec<u32> {
        self.normalize_mapped(text).0
    }

    /// normalize, with where each code point of the result comes from in `text`: for each, the index (in
    /// characters) of the first character it comes from, and one more entry, one past the last character used.
    /// A character that becomes several gives each of them its index; a kana and a following voiced mark that
    /// compose into one give it the kana's.
    pub fn normalize_mapped(&self, text: &str) -> (Vec<u32>, Vec<u32>) {
        let mut out: Vec<u32> = Vec::with_capacity(text.len());
        let mut from: Vec<u32> = Vec::with_capacity(text.len());
        let mut to: Vec<u32> = Vec::with_capacity(text.len());
        for (i, ch) in text.chars().enumerate() {
            let c = ch as u32;
            let i = i as u32;
            let mut push = |out: &mut Vec<u32>, r: u32| {
                let n = out.len();
                self.push_composed(out, r);
                if out.len() > n {
                    from.push(i);
                    to.push(i + 1);
                } else if let Some(last) = to.last_mut() {
                    *last = i + 1;
                }
            };
            match self.norm_lookup(c) {
                Some(rep) => {
                    for r in core::str::from_utf8(rep).unwrap_or("").chars() {
                        push(&mut out, r as u32);
                    }
                }
                None => push(&mut out, c),
            }
        }
        let start = out.iter().position(|&c| !self.is_whitespace(c)).unwrap_or(out.len());
        let end = out.iter().rposition(|&c| !self.is_whitespace(c)).map(|i| i + 1).unwrap_or(start);
        let mut map: Vec<u32> = from[start..end].to_vec();
        map.push(if end > start { to[end - 1] } else { 0 });
        let mut out: Vec<u32> = out[start..end].to_vec();
        let is_digit = |c: u32| self.props(c).gc == GC_ND;
        let is_kata = |c: u32| self.props(c).script == SC_KATAKANA;
        for i in 1..out.len().saturating_sub(1) {
            if out[i] == 'ー' as u32 && is_digit(out[i - 1]) && is_digit(out[i + 1]) {
                out[i] = '-' as u32;
            }
        }
        for i in 1..out.len().saturating_sub(1) {
            if out[i] == '=' as u32 && (is_kata(out[i - 1]) || out[i - 1] == 'ー' as u32) && is_kata(out[i + 1]) {
                out[i] = '・' as u32;
            }
        }
        (out, map)
    }

    fn push_composed(&self, out: &mut Vec<u32>, c: u32) {
        if c == 0x3099 || c == 0x309A {
            if let Some(&b) = out.last() {
                if let Some(x) = self.compose(b, c) {
                    *out.last_mut().unwrap() = x;
                    return;
                }
            }
        }
        out.push(c);
    }
}

pub fn push_utf8(s: &mut String, c: u32) {
    if let Some(ch) = char::from_u32(c) {
        s.push(ch);
    }
}
